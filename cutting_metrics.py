"""Conservative sampled contour measurement, not a manufacturing specification."""
from collections import defaultdict
import math
from cad_preflight import EPS, _on, _contact

MAX_CLEARANCE_PAIRS=300_000
MAX_HIERARCHY_CHECKS=300_000

def validate_clearance(value):
    if value is not None and (not math.isfinite(value) or not 0 < value <= 10000):
        raise ValueError('Minimum clearance must be >0 and <=10000 mm')

def _area(p):
    x,y=p[0]
    return abs(math.fsum((a[0]-x)*(b[1]-y)-(b[0]-x)*(a[1]-y) for a,b in zip(p,p[1:])))/2

def _bbox(p):
    return min(a[0] for a in p),min(a[1] for a in p),max(a[0] for a in p),max(a[1] for a in p)

def _box_distance(a,b):
    return math.hypot(max(a[0]-b[2],b[0]-a[2],0),max(a[1]-b[3],b[1]-a[3],0))

def _inside(point, ring):
    """Ray parity. Boundary points are ambiguous, not inside/outside."""
    x,y=point
    result=False
    for a,b in zip(ring,ring[1:]):
        if _on(a,b,point):raise ValueError('ambiguous_contour_boundary')
        if (a[1]>y)!=(b[1]>y) and x < a[0]+(y-a[1])*(b[0]-a[0])/(b[1]-a[1]):
            result=not result
    return result

def _assemble(geometry):
    """Build rings from clean closed paths and open paths with degree-two joins."""
    nodes=[];grid=defaultdict(list);adj=defaultdict(list);edges=[];rings=[]
    def node(p):
        key=tuple(math.floor(x/EPS) for x in p)
        matches=[i for dx in (-1,0,1) for dy in (-1,0,1)
                 for i in grid.get((key[0]+dx,key[1]+dy),()) if math.dist(p,nodes[i])<=EPS]
        if len(matches)>1:raise ValueError('ambiguous_endpoint_join')
        if matches:return matches[0]
        ident=len(nodes);nodes.append(p);grid[key].append(ident);return ident
    def add_ring(ids,points,approx):
        if len(points)<4 or math.dist(points[0],points[-1])>EPS:
            raise ValueError('not_closed')
        if points[0]!=points[-1]:
            approx=True
        points=points[:-1]+[points[0]]
        area=_area(points)
        if not math.isfinite(area) or area<=EPS**2:
            raise ValueError('degenerate_area')
        rings.append({'id':len(rings)+1,'geometry_ids':ids,'points':points,
                      'area_mm2':area,'approximate':approx,'bbox':_bbox(points)})
    for g in geometry:
        p=[tuple(v) for v in g['points']]
        if g['closed']:
            add_ring([g['id']],p,g['approximate'])
        else:
            a,b=node(p[0]),node(p[-1]);idx=len(edges)
            edges.append((a,b,g,p));adj[a].append(idx);adj[b].append(idx)
    if any(len(v)!=2 for v in adj.values()):
        raise ValueError('open_or_branched_endpoint')
    used=set()
    for start,(a,b,_,_) in enumerate(edges):
        if start in used:continue
        origin=a;current=a;idx=start;ids=[];points=[];approx=False
        while idx not in used:
            used.add(idx);u,v,g,p=edges[idx]
            if u!=current:
                if v!=current:raise ValueError('disconnected_path')
                u,v=v,u;p=p[::-1]
            if points and math.dist(points[-1],p[0])>EPS:raise ValueError('ambiguous_endpoint_join')
            if points and points[-1]!=p[0]:approx=True
            points.extend(p if not points else p[1:]);ids.append(g['id'])
            approx|=g['approximate'];current=v
            if current==origin:break
            remaining=[j for j in adj[current] if j not in used]
            if len(set(remaining))!=1:raise ValueError('ambiguous_loop')
            idx=remaining[0]
        if current!=origin:raise ValueError('open_loop')
        add_ring(ids,points,approx)
    return rings

def _nearest_point(p,a,b):
    dx,dy=b[0]-a[0],b[1]-a[1];den=dx*dx+dy*dy
    t=max(0,min(1,((p[0]-a[0])*dx+(p[1]-a[1])*dy)/den)) if den else 0
    q=(a[0]+t*dx,a[1]+t*dy)
    return math.dist(p,q),p,q

def _segment_distance(a,b,c,d):
    if _contact(a,b,c,d):
        # Unexpected contact after topology gate: fail closed instead of positioning a false marker.
        raise ValueError('ambiguous_contact')
    return min(_nearest_point(a,c,d),_nearest_point(b,c,d),_nearest_point(c,a,b),_nearest_point(d,a,b),key=lambda x:x[0])

def add_metrics(report, min_clearance=None):
    """Enrich an in-memory cutting report with explicit measurement/clearance scope."""
    validate_clearance(min_clearance)
    metrics={'status':'HOLD','net_area_mm2':None,'part_count':None,'hole_count':None,
             'approximate':report['approximate_curves'],'contours':[],
             'min_clearance_mm':min_clearance,'clearance_status':'HOLD' if min_clearance is not None else 'NOT_REQUESTED'}
    report['version']='0.3.0';report['metrics']=metrics
    def hold(reason):
        metrics['reason']=reason
        report['status']='REVIEW'
        report['findings'].append({'code':'METRICS_HOLD','geometry_ids':[],'reason':reason})
        return report
    if report['units']!='mm':return hold('millimetres_required')
    if not report['coverage_complete']:return hold('incomplete_geometry_coverage')
    if report['findings']:return hold('resolve_topology_findings_first')
    try:
        rings=_assemble(report['geometry'])
        if not rings:return hold('no_closed_contours')
        # For clean nonintersecting sampled rings, one vertex suffices for containment.
        parents={};checks=0
        for ring in rings:
            other_rings=[]
            x,y=ring['points'][0]
            for other in rings:
                if other['id']==ring['id']:continue
                lo_x,lo_y,hi_x,hi_y=other['bbox']
                if not(lo_x-EPS<=x<=hi_x+EPS and lo_y-EPS<=y<=hi_y+EPS):continue
                checks+=len(other['points'])-1
                if checks>MAX_HIERARCHY_CHECKS:return hold('containment_budget')
                if _inside((x,y),other['points']):
                    if other['area_mm2']<=ring['area_mm2']:return hold('ambiguous_containment_area')
                    other_rings.append(other)
            parents[ring['id']]=min(other_rings,key=lambda r:r['area_mm2'])['id'] if other_rings else None
        byid={r['id']:r for r in rings};out=[]
        for ring in rings:
            depth=0;parent=parents[ring['id']];seen={ring['id']}
            while parent is not None:
                if parent in seen:return hold('containment_cycle')
                seen.add(parent);depth+=1;parent=parents[parent]
            out.append({'id':ring['id'],'geometry_ids':ring['geometry_ids'],'depth':depth,
                        'role':'hole' if depth%2 else 'part','parent_id':parents[ring['id']],
                        'area_mm2':ring['area_mm2'],'approximate':ring['approximate']})
        for item in out:
            if item['role']=='part':
                item['net_area_mm2']=item['area_mm2']-math.fsum(
                    r['area_mm2'] for r in out if r['parent_id']==item['id'] and r['role']=='hole')
                if item['net_area_mm2']<=0:return hold('nonpositive_part_area')
        parts=[r for r in out if r['role']=='part'];holes=[r for r in out if r['role']=='hole']
        metrics.update(status='MEASURED',contours=out,part_count=len(parts),hole_count=len(holes),
                       approximate=any(r['approximate'] for r in out),
                       net_area_mm2=math.fsum(r['net_area_mm2'] for r in parts))
    except (ValueError, ArithmeticError):
        return hold('invalid_or_ambiguous_contours')
    if min_clearance is None:return report
    if len(rings)<2:
        metrics['clearance_status']='NOT_APPLICABLE'
        return report
    # Limit pair work, emit only distances below an explicit user threshold.
    segments={r['id']:[(a,b,_bbox([a,b])) for a,b in zip(r['points'],r['points'][1:])] for r in rings}
    count=0;hits=[]
    try:
        for i,r in enumerate(rings):
            for other in rings[i+1:]:
                count+=1
                if count>MAX_CLEARANCE_PAIRS:raise ValueError('clearance_budget')
                if _box_distance(r['bbox'],other['bbox'])>=min_clearance:continue
                best=min_clearance;near=None
                for a,b,box in segments[r['id']]:
                    for c,d,ob in segments[other['id']]:
                        count+=1
                        if count>MAX_CLEARANCE_PAIRS:raise ValueError('clearance_budget')
                        if _box_distance(box,ob)>=best:continue
                        distance,p,q=_segment_distance(a,b,c,d)
                        if distance<best:
                            best=distance;near=(p,q)
                if near is not None:
                    p,q=near
                    hits.append({'code':'CLEARANCE_BELOW_THRESHOLD',
                                 'geometry_ids':sorted(set(r['geometry_ids']+other['geometry_ids'])),
                                 'contour_ids':[r['id'],other['id']],
                                 'point':[(p[0]+q[0])/2,(p[1]+q[1])/2],
                                 'distance_mm':best,'threshold_mm':min_clearance,
                                 'approximate':r['approximate'] or other['approximate']})
                    if len(hits)>=1000:raise ValueError('findings_budget')
    except (ValueError,ArithmeticError):
        report['status']='REVIEW';metrics['clearance_status']='HOLD';metrics['clearance_reason']='comparison_budget_or_ambiguous_contact'
        report['findings'].extend(hits)
        report['findings'].append({'code':'CLEARANCE_INCOMPLETE','geometry_ids':[]})
        return report
    report['findings'].extend(hits)
    metrics['clearance_status']='REVIEW' if hits else 'NO_FINDINGS_IN_SCOPE'
    if hits:report['status']='REVIEW'
    return report
