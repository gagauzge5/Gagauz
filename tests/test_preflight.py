import hashlib,json,subprocess,sys,tempfile,unittest
from pathlib import Path
import ezdxf
import cad_preflight as cp

class TestPreflight(unittest.TestCase):
 def check(self, modify=lambda d:None):
  with tempfile.TemporaryDirectory() as td:
   p=Path(td)/'sample.dxf';d=ezdxf.new('R2010');d.units=4
   d.modelspace().add_line((0,0),(10,0));modify(d);d.saveas(p)
   before=hashlib.sha256(p.read_bytes()).hexdigest()
   r=cp.inspect(p)
   self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(),before)
   self.assertEqual(r['sha256'],before)
   self.assertFalse(r['production_approved'])
   return r
 def codes(self,r):return {i['code'] for i in r['findings']}
 def test_valid(self):
  r=self.check();self.assertEqual(r['units'],'mm');self.assertEqual(r['entity_counts'],{'LINE':1});self.assertEqual(r['status'],'NO_ISSUES_IN_SCOPE')
 def test_no_units(self):self.assertIn('NON_MM_UNITS',self.codes(self.check(lambda d:setattr(d,'units',0))))
 def test_reverse_duplicate(self):self.assertIn('DUPLICATE_LINE',self.codes(self.check(lambda d:d.modelspace().add_line((10,0),(0,0)))))
 def test_zero_line(self):self.assertIn('ZERO_LENGTH_LINE',self.codes(self.check(lambda d:d.modelspace().add_line((2,2),(2,2)))))
 def test_open_polyline(self):self.assertIn('OPEN_POLYLINE',self.codes(self.check(lambda d:d.modelspace().add_lwpolyline([(0,0),(5,5),(5,0)]))))
 def test_closed_rectangle(self):
  self.assertNotIn('SELF_CONTACT',self.codes(self.check(lambda d:d.modelspace().add_lwpolyline([(0,0),(5,0),(5,5),(0,5)],close=True))))
 def test_crossed_polyline(self):self.assertIn('SELF_CONTACT',self.codes(self.check(lambda d:d.modelspace().add_lwpolyline([(0,0),(5,5),(0,5),(5,0)],close=True))))
 def test_zero_segment(self):self.assertIn('ZERO_POLY_SEGMENT',self.codes(self.check(lambda d:d.modelspace().add_lwpolyline([(0,0),(0,0),(5,0)],close=True))))
 def test_bulge(self):self.assertIn('POLYLINE_NOT_CHECKED',self.codes(self.check(lambda d:d.modelspace().add_lwpolyline([(0,0,1),(5,0,0),(5,5,0)],format='xyb',close=True))))
 def test_block(self):
  def add(d):d.blocks.new('PART').add_line((0,0),(1,0));d.modelspace().add_blockref('PART',(0,0))
  self.assertIn('ENTITY_NOT_CHECKED',self.codes(self.check(add)))
 def test_duplicate_circles(self):
  def add(d):
   d.modelspace().add_circle((20,20),5);d.modelspace().add_circle((20,20),5)
  self.assertIn('DUPLICATE_CIRCLE',self.codes(self.check(add)))
 def test_malformed_cli(self):
  with tempfile.TemporaryDirectory() as td:
   p=Path(td)/'bad.dxf';p.write_text('broken')
   x=subprocess.run([sys.executable,'cad_preflight.py',str(p)],capture_output=True,text=True)
   self.assertEqual(x.returncode,2);self.assertEqual(json.loads(x.stdout)['status'],'INPUT_ERROR')
 def test_cli_review(self):
  with tempfile.TemporaryDirectory() as td:
   p=Path(td)/'test.dxf';d=ezdxf.new('R2010');d.units=0;d.saveas(p)
   x=subprocess.run([sys.executable,'cad_preflight.py',str(p)],capture_output=True,text=True)
   self.assertEqual(x.returncode,1);self.assertIn('NON_MM_UNITS',self.codes(json.loads(x.stdout)))
if __name__=='__main__':unittest.main()
