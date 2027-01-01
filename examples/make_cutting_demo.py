"""Generate a synthetic demonstration only; no customer geometry."""
from pathlib import Path
import ezdxf

d=ezdxf.new('R2010');d.units=4
m=d.modelspace()
for name in ('CLEAN','CROSSED','GAP','BLOCKS','CURVES'):
    d.layers.new(name)
def line(a,b,layer):
    m.add_line(a,b,dxfattribs={'layer':layer})
m.add_lwpolyline([(0,0),(95,0),(95,65),(0,65)],close=True,dxfattribs={'layer':'CLEAN'})
m.add_circle((25,32),10,dxfattribs={'layer':'CLEAN'})
m.add_circle((70,32),10,dxfattribs={'layer':'CLEAN'})
m.add_lwpolyline([(120,0),(200,65),(120,65),(200,0)],close=True,dxfattribs={'layer':'CROSSED'})
line((0,100),(95,100),'GAP');line((95.05,100),(95,158),'GAP')
line((95,158),(0,158),'GAP');line((0,158),(0,100),'GAP')
line((130,110),(200,110),'CROSSED');line((140,110),(188,110),'CROSSED')
line((167,95),(167,145),'CROSSED')
b=d.blocks.new('SYNTHETIC_PART');b.add_lwpolyline([(0,0,0),(50,0,0),(50,24,.5),(0,24,0)],format='xyb',close=True)
b.add_circle((25,12),5);m.add_blockref('SYNTHETIC_PART',(240,15),dxfattribs={'rotation':12,'layer':'BLOCKS'})
m.add_arc((270,110),25,0,180,dxfattribs={'layer':'CURVES'})
m.add_line((245,110),(295,110),dxfattribs={'layer':'CURVES'})
d.saveas(Path(__file__).with_name('demo_cutting.dxf'))
