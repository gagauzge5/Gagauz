"""Read-only DXF model-space diagnostics. Not engineering or manufacturing approval."""
from __future__ import annotations
import argparse
from collections import Counter
import hashlib
import io
import json
import math
from pathlib import Path
import sys
import ezdxf

EPS = 1e-8  # comparison in drawing units; not a manufacturing tolerance
MAX_BYTES = 20 * 1024 * 1024
MAX_VERTICES = 500


def _sign(a, b, c):
    cross = (b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0])
    return 0 if abs(cross) <= EPS * max(1, math.dist(a,b)) else (1 if cross > 0 else -1)


def _on(a, b, c):
    return _sign(a,b,c) == 0 and all(min(x,y)-EPS <= z <= max(x,y)+EPS for x,y,z in zip(a,b,c))


def _contact(a, b, c, d):
    return (_sign(a,b,c)*_sign(a,b,d) < 0 and _sign(c,d,a)*_sign(c,d,b) < 0) or any((_on(a,b,c),_on(a,b,d),_on(c,d,a),_on(c,d,b)))


def inspect(path: Path) -> dict:
    """Read an ASCII DXF once; return bounded diagnostics with source fingerprint."""
    with Path(path).open('rb') as f:
        raw = f.read(MAX_BYTES+1)
    if len(raw) > MAX_BYTES:
        raise ValueError('Input exceeds 20 MiB limit')
    if raw.startswith(b'AutoCAD Binary DXF'):
        raise ValueError('Binary DXF is not supported')
    # ezdxf accepts text streams; preserve legacy byte values for encoding detection.
    doc = ezdxf.read(io.StringIO(raw.decode('utf-8-sig',errors='surrogateescape'), newline=None))
    counts, findings, seen = Counter(), [], {}
    def issue(code, e=None, **extra):
        x = {'code':code, **extra}
        if e is not None:
            x.update(handle=str(e.dxf.handle),layer=e.dxf.layer,type=e.dxftype())
        findings.append(x)
    def duplicate(key, e, code):
        if key in seen:
            issue(code,e,other_handle=seen[key])
        else:
            seen[key]=str(e.dxf.handle)
    # Document audit can repair in-memory structures; report these and never save.
    audit = doc.audit()
    if audit.errors or audit.fixes:
        issue('DXF_AUDIT_FINDINGS',errors=len(audit.errors),fixes=len(audit.fixes))
    units = 'mm' if doc.units == 4 else f'INSUNITS_{doc.units}'
    if units != 'mm':
        issue('NON_MM_UNITS',units=units)
    for e in doc.modelspace():
        kind=e.dxftype(); counts[kind]+=1
        if kind == 'LINE':
            a,b=tuple(e.dxf.start),tuple(e.dxf.end)
            if not all(map(math.isfinite, a+b)) or abs(a[2])>EPS or abs(b[2])>EPS:
                issue('ENTITY_NOT_CHECKED',e,reason='nonfinite_or_nonplanar');continue
            if math.dist(a,b)<=EPS:issue('ZERO_LENGTH_LINE',e)
            duplicate(('LINE',*sorted((a,b))),e,'DUPLICATE_LINE')
        elif kind == 'CIRCLE':
            c=tuple(e.dxf.center);r=float(e.dxf.radius)
            if tuple(e.dxf.extrusion)!=(0.,0.,1.) or not all(map(math.isfinite,(*c,r))) or abs(c[2])>EPS:
                issue('ENTITY_NOT_CHECKED',e,reason='nonfinite_or_nonplanar');continue
            if r<=0:issue('INVALID_CIRCLE_RADIUS',e)
            duplicate(('CIRCLE',c,r),e,'DUPLICATE_CIRCLE')
        elif kind == 'LWPOLYLINE':
            if not e.closed:issue('OPEN_POLYLINE',e)
            if len(e)>MAX_VERTICES or tuple(e.dxf.extrusion)!=(0.,0.,1.) or abs(e.dxf.elevation)>EPS:
                issue('POLYLINE_NOT_CHECKED',e,reason='nonplanar_or_vertex_limit');continue
            xybs=[tuple(map(float,v)) for v in e.get_points('xyb')]
            if any(not all(map(math.isfinite,v)) or v[2]!=0 for v in xybs):
                issue('POLYLINE_NOT_CHECKED',e,reason='bulge_or_nonfinite');continue
            points=[v[:2] for v in xybs]
            if len(points)<(3 if e.closed else 2):
                issue('TOO_FEW_VERTICES',e);continue
            segments=list(zip(points,points[1:]+([points[0]] if e.closed else [])))
            for i,(a,b) in enumerate(segments):
                if math.dist(a,b)<=EPS:issue('ZERO_POLY_SEGMENT',e,segment=i)
                for j in range(i+2,len(segments)):
                    if e.closed and i==0 and j==len(segments)-1:continue
                    if _contact(a,b,*segments[j]):issue('SELF_CONTACT',e,segments=[i,j])
        else:
            issue('ENTITY_NOT_CHECKED',e,reason='unsupported_entity_type')
    if not counts:issue('EMPTY_MODELSPACE')
    return {'status':'REVIEW' if findings else 'NO_ISSUES_IN_SCOPE','production_approved':False,'sha256':hashlib.sha256(raw).hexdigest(),'units':units,'entity_counts':dict(sorted(counts.items())),'findings':findings}


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dxf',type=Path)
    parser.add_argument('--cutting',action='store_true',help='Opt-in bounded cutting geometry review')
    parser.add_argument('--gap',type=float,help='Near-gap threshold in mm (cutting profile)')
    parser.add_argument('--html',type=Path,help='Write NEW standalone HTML report (cutting profile)')
    parser.add_argument('--metrics',action='store_true',help='Measure clean closed contours (cutting profile)')
    parser.add_argument('--min-clearance',type=float,help='Explicit minimum boundary distance in mm (metrics profile)')
    parser.add_argument('--profile',type=Path,help='Local JSON threshold profile (metrics mode)')
    args=parser.parse_args(argv)
    if args.profile and not args.metrics:parser.error('--profile requires --metrics')
    if args.metrics and not args.cutting:parser.error('--metrics requires --cutting')
    if args.min_clearance is not None and not args.metrics:parser.error('--min-clearance requires --metrics')
    if args.html and not args.cutting:
        parser.error('--html requires --cutting')
    try:
        if args.cutting:
            from cutting_review import inspect_cutting
            from review_profiles import resolve_profile
            thresholds=resolve_profile(args.profile,args.gap,args.min_clearance)
            report=inspect_cutting(args.dxf,thresholds['gap_mm'])
            if args.metrics:
                from cutting_metrics import add_metrics
                report=add_metrics(report,thresholds['min_clearance_mm'])
            if args.html:
                from cutting_report import render_html
                if args.html.suffix.lower() not in {'.html','.htm'}:
                    raise ValueError('HTML output extension required')
                html=render_html(report)
                with args.html.open('x',encoding='utf-8',errors='replace') as out:
                    out.write(html)
        else:
            report=inspect(args.dxf)
    except (OSError,ValueError,UnicodeError,ezdxf.DXFError) as exc:
        # Avoid echoing personal file paths or arbitrary content to logs.
        report={'status':'INPUT_ERROR','production_approved':False,'error_type':type(exc).__name__}
    print(json.dumps(report,indent=2,ensure_ascii=True,allow_nan=False))
    return {'INPUT_ERROR':2,'REVIEW':1,'NO_ISSUES_IN_SCOPE':0}[report['status']]

if __name__=='__main__':sys.exit(main())
