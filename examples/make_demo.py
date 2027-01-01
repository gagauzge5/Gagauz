"""Generate fictitious DXF samples; no project data."""
from pathlib import Path
import ezdxf
root=Path(__file__).resolve().parent
for broken in (False,True):
    doc=ezdxf.new('R2010');doc.units=4;m=doc.modelspace()
    m.add_lwpolyline([(0,0),(40,0),(40,30),(0,30)],close=True)
    m.add_circle((20,15),3)
    if broken:
        m.add_line((1,1),(1,1));m.add_lwpolyline([(50,0),(80,30),(50,30),(80,0)],close=True)
        m.add_circle((20,15),3)
    doc.saveas(root/('demo_review.dxf' if broken else 'demo_clean.dxf'))
