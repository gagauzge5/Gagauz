import hashlib, json, subprocess, sys, tempfile, unittest
from pathlib import Path
import ezdxf

class CuttingTests(unittest.TestCase):
    def run_dxf(self, make, units=4, html=False):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'sample.dxf'; h=Path(td)/'review.html'
            d=ezdxf.new('R2010'); d.units=units; make(d); d.saveas(p)
            before=hashlib.sha256(p.read_bytes()).hexdigest()
            cmd=[sys.executable,'cad_preflight.py',str(p),'--cutting']
            if html: cmd+=['--html',str(h)]
            x=subprocess.run(cmd,capture_output=True,text=True)
            self.assertIn(x.returncode,(0,1),x.stderr)
            r=json.loads(x.stdout); self.assertFalse(r['production_approved'])
            self.assertEqual(before,r['sha256']); self.assertEqual(before,hashlib.sha256(p.read_bytes()).hexdigest())
            return r,h.read_text(encoding="utf-8") if html else ''
    def codes(self,r):return {x['code'] for x in r['findings']}
    def test_closed_lines(self):
        def make(d):
            m=d.modelspace(); pts=[(0,0),(20,0),(20,20),(0,20)]
            for a,b in zip(pts,pts[1:]+pts[:1]):m.add_line(a,b)
        r,_=self.run_dxf(make);self.assertEqual(r['status'],'NO_ISSUES_IN_SCOPE')
    def test_curves_and_block(self):
        def make(d):
            b=d.blocks.new('PART');b.add_circle((0,0),3)
            m=d.modelspace();m.add_blockref('PART',(40,50),dxfattribs={'rotation':90})
            m.add_arc((0,0),10,0,180);m.add_lwpolyline([(20,0,1),(30,0,0),(30,10,0)],format='xyb',close=True)
        r,_=self.run_dxf(make); self.assertEqual(len(r['geometry']),3)
        self.assertNotIn('UNSUPPORTED_GEOMETRY',self.codes(r))
        circle=next(e for e in r['geometry'] if e['type']=='CIRCLE')
        self.assertAlmostEqual(min(p[0] for p in circle['points']),37,delta=.1)
        self.assertAlmostEqual(max(p[1] for p in circle['points']),53,delta=.1)
        self.assertTrue(circle['source'].startswith('INSERT:'))
        self.assertTrue(r['approximate_curves'])
    def test_contacts(self):
        def make(d):
            m=d.modelspace();m.add_line((0,0),(10,0));m.add_line((5,-5),(5,5));m.add_line((2,0),(8,0))
        r,_=self.run_dxf(make); self.assertIn('CROSSING',self.codes(r));self.assertIn('OVERLAP',self.codes(r))
    def test_gap(self):
        def make(d):
            m=d.modelspace();m.add_line((0,0),(10,0));m.add_line((10.05,0),(20,0))
        r,_=self.run_dxf(make);self.assertIn('NEAR_GAP',self.codes(r)); self.assertIn('OPEN_ENDPOINT',self.codes(r))
    def test_nonmm_no_gap(self):
        def make(d):
            m=d.modelspace();m.add_line((0,0),(10,0));m.add_line((10.05,0),(20,0))
        r,_=self.run_dxf(make,units=1); self.assertIn('NON_MM_UNITS',self.codes(r));self.assertNotIn('NEAR_GAP',self.codes(r))
    def test_unsupported_and_nonplanar(self):
        def make(d):
            m=d.modelspace();m.add_line((0,0,3),(10,0,3));m.add_text('label')
        r,_=self.run_dxf(make);self.assertFalse(r['coverage_complete']);self.assertIn('UNSUPPORTED_GEOMETRY',self.codes(r))
    def test_html(self):
        def valid(d):
            d.layers.new('A&B'); d.modelspace().add_line((0,0),(10,0),dxfattribs={'layer':'A&B'})
        r,h=self.run_dxf(valid,html=True);self.assertIn('<svg',h);self.assertIn('A&amp;B',h);self.assertIn('OPEN_ENDPOINT',h)
    def test_html_no_overwrite(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'sample.dxf'; d=ezdxf.new();d.saveas(p)
            x=subprocess.run([sys.executable,'cad_preflight.py',str(p),'--cutting','--html',str(p)],capture_output=True,text=True)
            self.assertEqual(x.returncode,2);self.assertTrue(p.read_bytes().startswith(b'  0'))
            h=Path(td)/'existing.html';h.write_text('keep me')
            y=subprocess.run([sys.executable,'cad_preflight.py',str(p),'--cutting','--html',str(h)],capture_output=True,text=True)
            self.assertEqual(y.returncode,2);self.assertEqual(h.read_text(encoding="utf-8"),'keep me')
    def test_closed_contour_corner_touch(self):
        def make(d):
            m=d.modelspace();m.add_lwpolyline([(0,0),(10,0),(10,10),(0,10)],close=True)
            m.add_lwpolyline([(10,10),(20,10),(20,20),(10,20)],close=True)
        r,_=self.run_dxf(make);self.assertIn('TOUCH',self.codes(r))
    def test_crossing_marker(self):
        def make(d):
            m=d.modelspace();m.add_line((0,0),(10,10));m.add_line((0,8),(10,8))
        r,_=self.run_dxf(make);f=next(f for f in r['findings'] if f['code']=='CROSSING')
        self.assertAlmostEqual(f['point'][0],8)
        self.assertAlmostEqual(f['point'][1],8)
    def test_empty_block(self):
        def make(d):
            d.blocks.new('EMPTY');d.modelspace().add_blockref('EMPTY',(1,2))
        r,_=self.run_dxf(make);self.assertFalse(r['coverage_complete']);self.assertIn('UNSUPPORTED_GEOMETRY',self.codes(r))
if __name__=='__main__':unittest.main()
