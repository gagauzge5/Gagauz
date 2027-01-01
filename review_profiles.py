"""Local threshold presets; no process-specific manufacturing approval."""
import json,math
from pathlib import Path
DEFAULT={'name':'Custom review','gap_mm':0.1,'min_clearance_mm':None}
def _validate_number(value,limit,nullable=False):
    if nullable and value is None:return
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or not 0<value<=limit:
        raise ValueError('Invalid threshold')
def load_profile(path):
    with Path(path).open('rb') as f:raw=f.read(16385)
    if len(raw)>16384:raise ValueError('Profile too large')
    def unique(pairs):
        result={}
        for k,v in pairs:
            if k in result:raise ValueError('Duplicate profile key')
            result[k]=v
        return result
    v=json.loads(raw,object_pairs_hook=unique)
    if not isinstance(v,dict) or not set(v)<=set(DEFAULT):
        raise ValueError('Unknown profile setting')
    result={**DEFAULT,**v}
    if not isinstance(result['name'],str) or not 0<len(result['name'])<=100:
        raise ValueError('Invalid profile name')
    _validate_number(result['gap_mm'],10)
    _validate_number(result['min_clearance_mm'],10000,True)
    return result
def resolve_profile(path=None,gap=None,min_clearance=None):
    v=load_profile(path) if path is not None else DEFAULT.copy()
    if gap is not None:v['gap_mm']=gap
    if min_clearance is not None:v['min_clearance_mm']=min_clearance
    _validate_number(v['gap_mm'],10)
    _validate_number(v['min_clearance_mm'],10000,True)
    return v
