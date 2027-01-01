"""Read-only, bounded nonrecursive DXF batch review; new output directory only."""
from pathlib import Path
import argparse, csv, json, math, sys
from html import escape
import ezdxf
from cutting_review import inspect_cutting
from cutting_metrics import add_metrics,validate_clearance
from cutting_report import render_html

MAX_FILES=250
MAX_DIRECTORY_ENTRIES=10000

def safe_cell(value):
    value=str(value)
    return "'"+value if value.lstrip().startswith(('=','+','-','@')) or value.startswith(('\t','\r','\n')) else value

def collect_directory(source):
    files=[];skipped=0
    for i,f in enumerate(Path(source).iterdir()):
        if i>=MAX_DIRECTORY_ENTRIES:raise ValueError('Directory entry limit')
        if f.suffix.lower()!='.dxf':continue
        if f.is_symlink() or not f.is_file():skipped+=1;continue
        files.append(f)
        if len(files)>MAX_FILES:raise ValueError('DXF batch file limit')
    return files,skipped

def run_files(files,output,gap=.1,min_clearance=None,skipped=0,progress=None):
    from review_profiles import resolve_profile
    profile=resolve_profile(gap=gap,min_clearance=min_clearance)
    gap=profile['gap_mm'];min_clearance=profile['min_clearance_mm']
    output=Path(output)
    files=[Path(f) for f in files]
    if not files or len(files)>MAX_FILES:raise ValueError('Invalid file count')
    if any(f.suffix.lower()!='.dxf' or f.is_symlink() or not f.is_file() for f in files):
        raise ValueError('Only regular DXF files may be selected')
    if len({f.resolve() for f in files})!=len(files):raise ValueError('Duplicate input file')
    files.sort(key=lambda f:(f.name.casefold(),f.name,str(f)))
    output.mkdir(exist_ok=False)
    rows=[]
    for i,f in enumerate(files,1):
        ident=f'{i:04d}'
        try:
            r=add_metrics(inspect_cutting(f,gap),min_clearance)
        except (OSError,ValueError,UnicodeError,ezdxf.DXFError) as exc:
            r={'status':'INPUT_ERROR','production_approved':False,'error_type':type(exc).__name__}
        with (output/f'{ident}.json').open('x',encoding='utf-8') as out:
            json.dump(r,out,indent=2,ensure_ascii=True,allow_nan=False)
        has_html=r['status']!='INPUT_ERROR'
        if has_html:
            with (output/f'{ident}.html').open('x',encoding='utf-8',errors='replace') as out:
                out.write(render_html(r))
        m=r.get('metrics',{})
        rows.append({'file':f.name,'status':r['status'],'findings':len(r.get('findings',[])),
                     'area_mm2':m.get('net_area_mm2'),'metrics_status':m.get('status',''),
                     'clearance_status':m.get('clearance_status',''),'sha256':r.get('sha256',''),
                     'report':f'{ident}.html' if has_html else f'{ident}.json'})
        if progress:progress(i,len(files),f.name)
    with (output/'summary.csv').open('x',encoding='utf-8-sig',newline='') as out:
        writer=csv.DictWriter(out,fieldnames=list(rows[0]));writer.writeheader()
        for row in rows:
            writer.writerow({**row,'file':safe_cell(row['file'])})
    parts=['<!doctype html><meta charset="utf-8"><title>CAD Preflight batch review</title><style>body{font:15px system-ui;margin:28px;color:#243746}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #ccc;padding:9px;text-align:left;overflow-wrap:anywhere}tbody tr:nth-child(even){background:#f2f5f7}@media print{body{margin:0}a{color:inherit}}</style>',
           f'<h1>CAD Preflight 0.3 · Batch review</h1><p>{len(rows)} files · {skipped} symlinks/nonregular DXF skipped · Read-only, NOT approved for production.</p><table><thead><tr><th>File</th><th>Status</th><th>Findings</th><th>Net area mm²</th><th>Metrics</th><th>Clearance</th><th>Report</th></tr></thead><tbody>']
    for row in rows:
        vals=[row[k] for k in ('file','status','findings','area_mm2','metrics_status','clearance_status')]
        parts.append('<tr>'+''.join('<td>'+escape('' if v is None else str(v))+'</td>' for v in vals)+f'<td><a href="{row["report"]}">Open</a></td></tr>')
    parts.append('</tbody></table><p>Curves and joined endpoints can be approximate. No automated manufacturing approval. File-specific limitations are in each report.</p>')
    with (output/'index.html').open('x',encoding='utf-8',errors='replace') as out:out.write(''.join(parts))
    return {'files':len(rows),'skipped_nonregular':skipped,'review':sum(r['status']!='NO_ISSUES_IN_SCOPE' for r in rows),'production_approved':False}

def main(argv=None):
    from review_profiles import resolve_profile
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path);p.add_argument('output',type=Path)
    p.add_argument('--gap',type=float);p.add_argument('--min-clearance',type=float)
    p.add_argument('--profile',type=Path)
    a=p.parse_args(argv)
    try:
        v=resolve_profile(a.profile,a.gap,a.min_clearance)
        files,skipped=collect_directory(a.source)
        result=run_files(files,a.output,v['gap_mm'],v['min_clearance_mm'],skipped)
        print(json.dumps(result))
        return 1 if skipped or result['review'] else 0
    except (OSError,ValueError,UnicodeError) as exc:
        print(json.dumps({'status':'INPUT_ERROR','error_type':type(exc).__name__,'production_approved':False}))
        return 2

if __name__=='__main__':sys.exit(main())
