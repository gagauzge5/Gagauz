"""Bounded, opt-in, read-only planar DXF cutting review; never a release gate."""
from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path
import hashlib
import io
import math
import ezdxf
from ezdxf.path import make_path
from cad_preflight import EPS, MAX_BYTES, MAX_VERTICES, _sign, _contact

FLATNESS = 0.02  # curve sampling in drawing units; not a certified error bound
MAX_SEGMENTS = 4000
MAX_PATHS = 1000
MAX_PAIRS = 200000
MAX_FINDINGS = 2000
MAX_COORD = 1e9
MAX_BLOCK_DEPTH = 8
MAX_ENTITIES = 3000
SUPPORTED = {'LINE', 'ARC', 'CIRCLE', 'LWPOLYLINE', 'POLYLINE', 'ELLIPSE', 'SPLINE'}


def inspect_cutting(path: Path, gap: float = 0.1) -> dict:
    if not math.isfinite(gap) or not 0 < gap <= 10:
        raise ValueError('Gap must be >0 and <=10 mm')
    with Path(path).open('rb') as f:
        raw = f.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES or raw.startswith(b'AutoCAD Binary DXF'):
        raise ValueError('Unsupported input size or binary DXF')
    doc = ezdxf.read(io.StringIO(raw.decode('utf-8-sig', errors='surrogateescape'), newline=None))
    audit = doc.audit()
    units = 'mm' if doc.units == 4 else f'INSUNITS_{doc.units}'
    findings, geometry, counts = [], [], Counter()
    coverage, approximate, visited, segment_count = True, False, 0, 0

    def issue(code, ids=(), point=None, **data):
        nonlocal coverage
        if len(findings) >= MAX_FINDINGS:
            coverage = False
            return
        f = {'code': code, 'geometry_ids': list(ids), **data}
        if point is not None:
            f['point'] = list(point)
        findings.append(f)

    def unsupported(source, kind, reason):
        nonlocal coverage
        coverage = False
        issue('UNSUPPORTED_GEOMETRY', source=source, type=kind, reason=reason)

    if audit.errors or audit.fixes:
        coverage = False
        issue('DXF_AUDIT_FINDINGS', errors=len(audit.errors), fixes=len(audit.fixes))
    if units != 'mm':
        issue('NON_MM_UNITS', units=units)

    def visit(entity, source, depth=0, inherited_layer=None):
        nonlocal visited, segment_count, approximate, coverage
        kind = entity.dxftype()
        visited += 1
        if visited > MAX_ENTITIES or len(geometry) >= MAX_PATHS:
            if visited == MAX_ENTITIES + 1 or len(geometry) == MAX_PATHS:
                unsupported(source, kind, 'entity_or_path_budget')
            return
        layer = entity.dxf.get('layer', '0')
        if layer == '0' and inherited_layer:
            layer = inherited_layer
        if kind == 'INSERT':
            if depth >= MAX_BLOCK_DEPTH or entity.mcount > 100:
                unsupported(source, kind, 'block_depth_or_array_limit')
                return
            def skipped(e, reason):
                unsupported(source, e.dxftype(), 'unsupported_block_transform')
            try:
                first_visited = visited
                instances = entity.multi_insert() if entity.mcount > 1 else [entity]
                for n, inst in enumerate(instances):
                    for i, sub in enumerate(inst.virtual_entities(skipped_entity_callback=skipped)):
                        if visited >= MAX_ENTITIES:
                            unsupported(source, kind, 'entity_budget')
                            return
                        visit(sub, f'{source}/{n}:{i}', depth + 1, layer)
                if visited==first_visited:
                    unsupported(source,kind,'empty_block')
            except (ValueError, TypeError, ArithmeticError, ezdxf.DXFError, RecursionError):
                unsupported(source, kind, 'block_expansion_failed')
            return
        if kind not in SUPPORTED:
            unsupported(source, kind, 'unsupported_type')
            return
        try:
            if kind in {'LWPOLYLINE','POLYLINE'} and len(entity) > MAX_VERTICES:
                unsupported(source, kind, 'vertex_limit')
                return
            curve = kind in {'ARC','CIRCLE','ELLIPSE','SPLINE'} or bool(getattr(entity,'has_arc',False))
            # Explicitly avoid projecting tilted/3D geometry onto XY.
            if kind == 'POLYLINE' and not entity.is_2d_polyline:
                unsupported(source, kind, 'not_2d_polyline')
                return
            if kind in {'ARC','CIRCLE','LWPOLYLINE','POLYLINE'} and tuple(entity.dxf.get('extrusion',(0,0,1))) != (0.,0.,1.):
                unsupported(source, kind, 'non_world_xy_extrusion')
                return
            if kind == 'LINE':
                vertices = [entity.dxf.start, entity.dxf.end]
                closed = False
            else:
                p = make_path(entity)
                vertices = p.flattening(FLATNESS, segments=8)
                closed = p.is_closed
            points = []
            remaining = MAX_SEGMENTS - segment_count
            for v in vertices:
                if len(points) > min(remaining, 1000):
                    unsupported(source, kind, 'segment_budget')
                    return
                x,y,z = tuple(v)
                if not all(map(math.isfinite,(x,y,z))) or abs(z) > EPS or max(abs(x),abs(y)) > MAX_COORD:
                    unsupported(source, kind, 'nonfinite_nonplanar_or_coordinate_limit')
                    return
                points.append((x,y))
            if len(points) < 2:
                unsupported(source, kind, 'empty_or_degenerate_path')
                return
            if closed and math.dist(points[0],points[-1]) > EPS:
                points.append(points[0])
            elif closed:
                points[-1] = points[0]
            if len(points)-1 > remaining:
                unsupported(source, kind, 'segment_budget')
                return
            ident = len(geometry)+1
            g = {'id':ident,'source':source,'layer':layer,'type':kind,'closed':closed,
                 'approximate':curve,'points':points}
            geometry.append(g)
            approximate |= curve
            segment_count += len(points)-1
            # DXF path conversion may discard coincident polyline vertices: inspect original XY too.
            if kind == 'LWPOLYLINE':
                original = [tuple(v) for v in entity.get_points('xy')]
                pairs = zip(original, original[1:]+([original[0]] if entity.closed and original else []))
                for i,(a,b) in enumerate(pairs):
                    if math.dist(a,b)<=EPS:
                        issue('ZERO_LENGTH_SEGMENT',[ident],a,segment=i)
        except (ValueError, TypeError, AttributeError, ArithmeticError, ezdxf.DXFError, RecursionError):
            unsupported(source, kind, 'geometry_conversion_failed')

    for entity in doc.modelspace():
        kind = entity.dxftype()
        counts[kind] += 1
        if visited >= MAX_ENTITIES:
            unsupported(str(entity.dxf.handle),kind,'entity_budget')
            break
        visit(entity, f'{kind}:{entity.dxf.handle}')

    if not counts:
        issue('EMPTY_MODELSPACE')

    segments = []
    endpoints = []
    # segments (xmin,xmax,ymin,ymax, geometry, index, a,b)
    for g in geometry:
        pts = g['points']
        if not g['closed']:
            endpoints.extend([(g['id'],pts[0]),(g['id'],pts[-1])])
        for i,(a,b) in enumerate(zip(pts,pts[1:])):
            if math.dist(a,b)<=EPS:
                issue('ZERO_LENGTH_SEGMENT',[g['id']],a,segment=i)
                continue
            segments.append((min(a[0],b[0]),max(a[0],b[0]),min(a[1],b[1]),max(a[1],b[1]),g,i,a,b))
    segments.sort(key=lambda s:s[0])
    comparisons=0
    limited=False
    for i,s in enumerate(segments):
        for j in range(i+1,len(segments)):
            t=segments[j]
            if t[0]>s[1]+EPS: break
            comparisons+=1
            if comparisons>MAX_PAIRS:
                limited=True;break
            if t[2]>s[3]+EPS or s[2]>t[3]+EPS:continue
            g,k,a,b=s[4:]; h,l,c,d=t[4:]
            same=g['id']==h['id']
            if same and (abs(k-l)<=1 or (g['closed'] and {k,l}=={0,len(g['points'])-2})):
                # Adjacent edges may backtrack/overlap, but normal common endpoints are okay.
                adjacent=True
            else: adjacent=False
            if not _contact(a,b,c,d):continue
            signs=(_sign(a,b,c),_sign(a,b,d),_sign(c,d,a),_sign(c,d,b))
            axis=0 if abs(a[0]-b[0])>=abs(a[1]-b[1]) else 1
            overlap=min(max(a[axis],b[axis]),max(c[axis],d[axis]))-max(min(a[axis],b[axis]),min(c[axis],d[axis]))
            mid=((max(s[0],t[0])+min(s[1],t[1]))/2,(max(s[2],t[2])+min(s[3],t[3]))/2)
            ids=sorted({g['id'],h['id']})
            approx=g['approximate'] or h['approximate']
            if signs==(0,0,0,0) and overlap>EPS:
                issue('OVERLAP',ids,mid,approximate=approx)
            elif adjacent:continue
            elif same:
                issue('SELF_CONTACT',ids,mid,approximate=approx)
            elif signs[0]*signs[1]<0 and signs[2]*signs[3]<0:
                u=(b[0]-a[0],b[1]-a[1]);v=(d[0]-c[0],d[1]-c[1])
                w=(c[0]-a[0],c[1]-a[1]);den=u[0]*v[1]-u[1]*v[0]
                f=(w[0]*v[1]-w[1]*v[0])/den
                issue('CROSSING',ids,(a[0]+f*u[0],a[1]+f*u[1]),approximate=approx)
            else:
                join=next((p for p in (a,b) for q in (c,d) if math.dist(p,q)<=EPS),None)
                # Only joins of whole open path endpoints are normal.
                normal_join=(join is not None and not g['closed'] and not h['closed']
                    and any(math.dist(join,p)<=EPS for p in (g['points'][0],g['points'][-1]))
                    and any(math.dist(join,p)<=EPS for p in (h['points'][0],h['points'][-1])))
                if not normal_join:
                    issue('TOUCH',ids,join if join is not None else mid,approximate=approx)
            # Distinct geometry endpoint joins are classified by endpoint degree below.
        if limited:break
    if limited:
        coverage=False;issue('COMPARISON_LIMIT',reason='segment_pairs')
    # Join exact endpoints only; near gaps are never snapped. Grid ensures bounded comparisons.
    grid=defaultdict(list)
    for idx,(_,p) in enumerate(endpoints):
        key=(math.floor(p[0]/EPS),math.floor(p[1]/EPS))
        grid[key].append(idx)
    dangling=[]
    for idx,(ident,p) in enumerate(endpoints):
        k=(math.floor(p[0]/EPS),math.floor(p[1]/EPS))
        neighbors=[]
        for dx in (-1,0,1):
            for dy in (-1,0,1):
                for q in grid.get((k[0]+dx,k[1]+dy),()):
                    if q!=idx and math.dist(p,endpoints[q][1])<=EPS:
                        neighbors.append(q)
                        if len(neighbors)>1:break
                if len(neighbors)>1:break
            if len(neighbors)>1:break
        if not neighbors:
            dangling.append((ident,p));issue('OPEN_ENDPOINT',[ident],p)
        elif len(neighbors)>1:
            issue('BRANCHED_ENDPOINT',[ident],p)
    if units=='mm':
        possible=0
        dangling.sort(key=lambda row:row[1][0])
        for i,(gid,p) in enumerate(dangling):
            for j in range(i+1,len(dangling)):
                hid,q=dangling[j]
                if q[0]-p[0]>gap:break
                possible+=1
                if possible>MAX_PAIRS:break
                dist=math.dist(p,q)
                if EPS<dist<=gap:
                    issue('NEAR_GAP',sorted({gid,hid}),((p[0]+q[0])/2,(p[1]+q[1])/2),distance_mm=dist)
            if possible>MAX_PAIRS:break
        if possible>MAX_PAIRS:
            coverage=False;issue('COMPARISON_LIMIT',reason='gap_pairs')
    if not coverage and not findings:
        issue('INCOMPLETE_COVERAGE')
    return {'version':'0.2.0','profile':'cutting','status':'REVIEW' if findings or not coverage else 'NO_ISSUES_IN_SCOPE',
            'production_approved':False,'sha256':hashlib.sha256(raw).hexdigest(),
            'units':units,'entity_counts':dict(sorted(counts.items())),'findings':findings,
            'geometry':geometry,'coverage_complete':coverage,'approximate_curves':approximate,
            'sampling_distance_units':FLATNESS,'gap_mm':gap if units=='mm' else None}
