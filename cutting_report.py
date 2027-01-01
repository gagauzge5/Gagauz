"""Offline standalone HTML/SVG view of a cutting review result."""
from html import escape
import math

def render_html(report):
    e=lambda v:escape(str(v),quote=True)
    geom=report['geometry']; findings=report['findings']
    points=[p for g in geom for p in g['points']]
    minx=min((p[0] for p in points),default=0); maxx=max((p[0] for p in points),default=1)
    miny=min((p[1] for p in points),default=0); maxy=max((p[1] for p in points),default=1)
    span=max(maxx-minx,maxy-miny,1); pad=span*.06
    view=(minx-pad,-maxy-pad,max(maxx-minx,span*.05)+pad*2,max(maxy-miny,span*.05)+pad*2)
    flagged={i for f in findings for i in f['geometry_ids']}
    shapes=[]
    for g in geom:
        pts=' '.join(f'{x:.12g},{-y:.12g}' for x,y in g['points'])
        label=e(f"{g['source']} · {g['layer']} · {g['type']}")
        shapes.append(f'<polyline id="g{g["id"]}" class="shape {"flag" if g["id"] in flagged else ""}" points="{pts}"><title>{label}</title></polyline>')
    markers=[]
    for n,f in enumerate(findings,1):
        if 'point' not in f:continue
        x,y=f['point']
        markers.append(f'<circle id="m{n}" class="marker" cx="{x:.12g}" cy="{-y:.12g}" r="{span*.007:.12g}"><title>{e(f["code"])}</title></circle>')
    rows=[]
    for n,f in enumerate(findings,1):
        ids=','.join(str(i) for i in f['geometry_ids'])
        details='; '.join(f'{k}: {v}' for k,v in f.items() if k not in ('code','geometry_ids','point'))
        sources=', '.join(f'{g["source"]} · {g["layer"]}' for g in geom if g['id'] in f['geometry_ids'])
        rows.append(f'<button class="finding" data-ids="{ids}" data-marker="m{n}"><b>{e(f["code"])}</b><span>{e(sources or f.get("source",""))}</span><small>{e(details)}</small></button>')
    status=e(report['status']); units=e(report['units'])
    metrics=report.get('metrics')
    metric_html=''
    if metrics:
        area=metrics.get('net_area_mm2')
        area_text=f'{area:.6g}' if area is not None else 'HOLD'
        metric_html=f'<p>Metrics: {e(metrics["status"])} · Net area: {area_text} mm² · Parts: {e(metrics.get("part_count"))} · Holes: {e(metrics.get("hole_count"))} · Approximate: {e(metrics["approximate"])} · Clearance: {e(metrics["clearance_status"])}</p>'
    return f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>CAD Preflight {e(report.get("version","0.2.0"))} | Review</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#101b22;color:#e5edf1;font:15px system-ui}}header{{padding:22px;border-bottom:1px solid #40505a}}h1{{margin:0 0 8px;font-size:23px}}p{{margin:5px 0;color:#afc2ce}}main{{display:grid;grid-template-columns:minmax(0,2fr) minmax(270px,1fr);gap:14px;padding:14px}}.panel{{background:#172832;border:1px solid #40505a;border-radius:12px;padding:12px}}svg{{width:100%;height:min(68vh,750px);background:#0b141a;border-radius:8px;display:block}}.shape{{stroke:#87b6c8;stroke-width:1.6;vector-effect:non-scaling-stroke;fill:none}}.flag{{stroke:#e79b49}}.marker{{stroke:#fa7d62;stroke-width:1.5;vector-effect:non-scaling-stroke;fill:#fa7d6250}}.selected{{stroke:#fff56e;stroke-width:4}}.finding{{display:block;width:100%;background:#21333e;color:#eef6fa;border:0;border-bottom:1px solid #40505a;text-align:left;padding:10px;cursor:pointer}}.finding span,.finding small{{display:block;overflow-wrap:anywhere;color:#b8c5cc}}.finding:focus{{outline:2px solid #fff56e}}.items{{max-height:68vh;overflow:auto}}button{{padding:7px;margin:2px;border-radius:5px}}code{{overflow-wrap:anywhere}}@media(max-width:700px){{main{{grid-template-columns:1fr}}svg{{height:48vh}}}}
</style><header><h1>CAD Preflight {e(report.get("version","0.2.0"))} · Cutting review</h1><p>{status} · {units} · {len(geom)} geometry paths · {len(findings)} findings</p><p>Read-only diagnostic, NOT approved for production. Curves sampled: {e(report['approximate_curves'])}; coverage incomplete: {e(not report['coverage_complete'])}.</p>{metric_html}</header>
<main><section class="panel"><div><button id="zi">Zoom +</button><button id="zo">Zoom −</button><button id="reset">Reset</button><button id="marks">Toggle markers</button></div><svg id="drawing" viewBox="{' '.join(str(v) for v in view)}" xmlns="http://www.w3.org/2000/svg">{''.join(shapes)}<g id="markers">{''.join(markers)}</g></svg><p>Blue: reviewed geometry · amber: flagged geometry · red: approximate finding locations.</p><p>SHA-256: <code>{e(report['sha256'])}</code></p></section><section class="panel"><h2>Findings / Замечания</h2><p>Select a finding to highlight its paths.</p><div class="items">{''.join(rows) or '<p>No findings in checked scope.</p>'}</div></section></main>
<script>
const drawing=document.querySelector('#drawing'), original=drawing.getAttribute('viewBox').split(' ').map(Number);
function zoom(f){{let v=drawing.getAttribute('viewBox').split(' ').map(Number),w=v[2]*f,h=v[3]*f;drawing.setAttribute('viewBox',[v[0]+(v[2]-w)/2,v[1]+(v[3]-h)/2,w,h].join(' '))}}
document.querySelector('#zi').onclick=()=>zoom(.75);document.querySelector('#zo').onclick=()=>zoom(1.33);document.querySelector('#reset').onclick=()=>drawing.setAttribute('viewBox',original.join(' '));
document.querySelector('#marks').onclick=()=>{{let m=document.querySelector('#markers');m.style.display=m.style.display==='none'?'':'none'}};
for(const b of document.querySelectorAll('.finding'))b.onclick=()=>{{for(const x of document.querySelectorAll('.selected'))x.classList.remove('selected');for(const id of b.dataset.ids.split(','))document.getElementById('g'+id)?.classList.add('selected');document.getElementById(b.dataset.marker)?.classList.add('selected')}};
</script></html>'''
