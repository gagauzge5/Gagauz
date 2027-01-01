"""Generate three synthetic fixtures in a new directory."""
from pathlib import Path
import argparse
import ezdxf

p=argparse.ArgumentParser(description=__doc__);p.add_argument('directory',type=Path)
a=p.parse_args();a.directory.mkdir(exist_ok=False)
def rectangle(m,x,y,w,h):
    m.add_lwpolyline([(x,y),(x+w,y),(x+w,y+h),(x,y+h)],close=True)
def file(name,draw):
    d=ezdxf.new('R2010');d.units=4;draw(d.modelspace());d.saveas(a.directory/name)
def good(m):
    rectangle(m,0,0,100,100);rectangle(m,10,10,20,20)
    rectangle(m,120,0,60,40);m.add_circle((150,20),5)
def narrow(m):
    rectangle(m,0,0,100,100);rectangle(m,.4,10,10,10)
def bad(m):
    m.add_lwpolyline([(0,0),(20,20),(0,20),(20,0)],close=True)
file('01_clean.dxf',good);file('02_narrow_clearance.dxf',narrow);file('03_crossing.dxf',bad)
