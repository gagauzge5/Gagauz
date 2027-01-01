import csv, hashlib, json, math, subprocess, sys, tempfile, unittest
from pathlib import Path
import ezdxf

def rectangle(m,x,y,w,h):
    return m.add_lwpolyline([(x,y),(x+w,y),(x+w,y+h),(x,y+h)],close=True)

class MetricsTests(unittest.TestCase):
    def run_metric(self, make, units=4, clearance=None, html=False):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'fixture.dxf';h=Path(t)/'review.html'
            d=ezdxf.new('R2010');d.units=units;make(d.modelspace());d.saveas(p)
            before=hashlib.sha256(p.read_bytes()).hexdigest()
            cmd=[sys.executable,'cad_preflight.py',str(p),'--cutting','--metrics']
            if clearance is not None:cmd+=['--min-clearance',str(clearance)]
            if html:cmd+=['--html',str(h)]
            x=subprocess.run(cmd,capture_output=True,text=True)
            self.assertIn(x.returncode,(0,1),x.stderr)
            r=json.loads(x.stdout); self.assertFalse(r['production_approved'])
            self.assertEqual(before,hashlib.sha256(p.read_bytes()).hexdigest())
            return r,h.read_text(encoding="utf-8") if html else ''
    def test_nested_hole_and_island(self):
        def draw(m):
            rectangle(m,0,0,100,100);rectangle(m,10,10,40,40);rectangle(m,20,20,10,10)
        r,h=self.run_metric(draw,html=True);a=r['metrics']
        self.assertEqual(a['status'],'MEASURED');self.assertEqual(a['net_area_mm2'],8500)
        self.assertEqual(a['part_count'],2);self.assertEqual(a['hole_count'],1)
        self.assertIn('8500',h)
    def test_separate_line_loop(self):
        def draw(m):
            p=[(0,0),(10,0),(10,10),(0,10)]
            for a,b in zip(p,p[1:]+p[:1]):m.add_line(a,b)
        r,_=self.run_metric(draw);self.assertEqual(r['metrics']['net_area_mm2'],100)
        self.assertEqual(r['metrics']['part_count'],1)
    def test_open_holds(self):
        r,_=self.run_metric(lambda m:m.add_line((0,0),(10,0)))
        self.assertEqual(r['metrics']['status'],'HOLD');self.assertIsNone(r['metrics']['net_area_mm2'])
    def test_unsupported_holds(self):
        def draw(m):
            rectangle(m,0,0,5,5);m.add_text('label')
        r,_=self.run_metric(draw);self.assertEqual(r['metrics']['status'],'HOLD')
    def test_units_hold(self):
        r,_=self.run_metric(lambda m:rectangle(m,0,0,10,10),units=1)
        self.assertEqual(r['metrics']['status'],'HOLD')
    def test_clearance_below_user_threshold(self):
        def draw(m):
            rectangle(m,0,0,100,100);rectangle(m,.4,10,10,10)
        r,_=self.run_metric(draw,clearance=1)
        f=next(f for f in r['findings'] if f['code']=='CLEARANCE_BELOW_THRESHOLD')
        self.assertAlmostEqual(f['distance_mm'],.4)
        self.assertEqual(r['metrics']['clearance_status'],'REVIEW')
        self.assertEqual(r['status'],'REVIEW')
    def test_clearance_adequate(self):
        def draw(m):
            rectangle(m,0,0,100,100);rectangle(m,10,10,10,10)
        r,_=self.run_metric(draw,clearance=1);self.assertEqual(r['metrics']['clearance_status'],'NO_FINDINGS_IN_SCOPE')
    def test_curve_approximate_area(self):
        r,_=self.run_metric(lambda m:m.add_circle((0,0),10))
        self.assertTrue(r['metrics']['approximate'])
        self.assertAlmostEqual(r['metrics']['net_area_mm2'],math.pi*100,delta=2)
    def test_batch(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);inp=root/'in';out=root/'out';inp.mkdir()
            d=ezdxf.new('R2010');d.units=4;rectangle(d.modelspace(),0,0,10,10);d.saveas(inp/'good.DXF')
            (inp/'bad.dxf').write_text('invalid');(inp/'ignore.txt').write_text('not a drawing')
            before=hashlib.sha256((inp/'good.DXF').read_bytes()).hexdigest()
            cmd=[sys.executable,'batch_preflight.py',str(inp),str(out)]
            res=subprocess.run(cmd,capture_output=True,text=True)
            self.assertEqual(res.returncode,1,res.stderr)
            with (out/'summary.csv').open(encoding='utf-8-sig',newline='') as f:rows=list(csv.DictReader(f))
            self.assertEqual(len(rows),2); self.assertEqual({r['status'] for r in rows},{'NO_ISSUES_IN_SCOPE','INPUT_ERROR'})
            self.assertIn('good.DXF',(out/'index.html').read_text(encoding='utf-8'))
            self.assertEqual(before,hashlib.sha256((inp/'good.DXF').read_bytes()).hexdigest())
            res=subprocess.run(cmd,capture_output=True,text=True);self.assertEqual(res.returncode,2)
    def test_self_crossing_holds(self):
        r,_=self.run_metric(lambda m:m.add_lwpolyline([(0,0),(10,10),(0,10),(10,0)],close=True))
        self.assertEqual(r['metrics']['status'],'HOLD');self.assertIsNone(r['metrics']['net_area_mm2'])
    def test_clearance_disjoint_parts(self):
        def draw(m):
            rectangle(m,0,0,10,10);rectangle(m,10.25,0,10,10)
        r,_=self.run_metric(draw,clearance=.5)
        self.assertEqual(r['metrics']['part_count'],2)
        f=next(f for f in r['findings'] if f['code']=='CLEARANCE_BELOW_THRESHOLD')
        self.assertAlmostEqual(f['distance_mm'],.25)
    def test_invalid_clearance_and_flags(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'fixture.dxf';d=ezdxf.new('R2010');d.units=4;rectangle(d.modelspace(),0,0,10,10);d.saveas(p)
            base=[sys.executable,'cad_preflight.py',str(p)]
            for opts in (['--metrics'],['--cutting','--min-clearance','1'],['--cutting','--metrics','--min-clearance','nan']):
                x=subprocess.run(base+opts,capture_output=True,text=True);self.assertEqual(x.returncode,2)
    def test_batch_formula_and_symlink(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);inp=root/'in';out=root/'out';inp.mkdir()
            d=ezdxf.new('R2010');d.units=4;rectangle(d.modelspace(),0,0,10,10);p=inp/'=1+1.dxf';d.saveas(p)
            try:(inp/'linked.dxf').symlink_to(p)
            except OSError:self.skipTest('symlinks unavailable')
            x=subprocess.run([sys.executable,'batch_preflight.py',str(inp),str(out)],capture_output=True,text=True)
            self.assertEqual(x.returncode,1)
            self.assertEqual(json.loads(x.stdout)['skipped_nonregular'],1)
            with (out/'summary.csv').open(encoding='utf-8-sig',newline='') as f:rows=list(csv.DictReader(f))
            self.assertEqual(len(rows),1);self.assertEqual(rows[0]['file'],"'=1+1.dxf")
    def test_clearance_budget_reports_hold(self):
        from unittest.mock import patch
        from cutting_metrics import add_metrics
        from cutting_review import inspect_cutting
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'f.dxf';d=ezdxf.new('R2010');d.units=4
            rectangle(d.modelspace(),0,0,100,100);rectangle(d.modelspace(),.4,10,10,10);d.saveas(p)
            with patch('cutting_metrics.MAX_CLEARANCE_PAIRS',1):r=add_metrics(inspect_cutting(p),1)
            self.assertEqual(r['metrics']['clearance_status'],'HOLD')
            self.assertEqual(r['status'],'REVIEW')
if __name__=='__main__':unittest.main()
