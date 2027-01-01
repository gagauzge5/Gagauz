import json, subprocess, sys, tempfile, unittest
from pathlib import Path
import ezdxf

class ProfilesGuiTests(unittest.TestCase):
    def make_input(self,root):
        p=root/'a.dxf';d=ezdxf.new('R2010');d.units=4
        m=d.modelspace();m.add_lwpolyline([(0,0),(100,0),(100,100),(0,100)],close=True)
        m.add_lwpolyline([(.4,10),(10.4,10),(10.4,20),(.4,20)],close=True)
        d.saveas(p);return p
    def test_profile_loaded_and_override(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);f=self.make_input(root);p=root/'laser.json'
            p.write_text(json.dumps({'name':'laser example','gap_mm':.2,'min_clearance_mm':1}))
            base=[sys.executable,'cad_preflight.py',str(f),'--cutting','--metrics','--profile',str(p)]
            x=subprocess.run(base,capture_output=True,text=True);self.assertEqual(x.returncode,1,x.stderr)
            r=json.loads(x.stdout);self.assertEqual(r['metrics']['min_clearance_mm'],1);self.assertEqual(r['gap_mm'],.2)
            y=subprocess.run(base+['--min-clearance','.2'],capture_output=True,text=True)
            self.assertEqual(y.returncode,0,y.stderr)
    def test_reject_unknown_and_invalid_profile(self):
        from review_profiles import load_profile
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'profile.json'
            for data in ({'gap_mm':True},{'gap_mm':.1,'auto_approve':True},{'min_clearance_mm':-1},{'gap_mm':float('nan')}):
                p.write_text(json.dumps(data))
                with self.assertRaises(ValueError):load_profile(p)
    def test_gui_controller_uses_selected_files(self):
        from gui_preflight import analyze_selection
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);f=self.make_input(root);out=root/'new'
            messages=[]
            result=analyze_selection([f],out,.1,1,lambda done,total,name:messages.append((done,total,name)))
            self.assertEqual(result['files'],1);self.assertEqual(result['review'],1)
            self.assertEqual(messages,[(1,1,'a.dxf')]);self.assertTrue((out/'index.html').exists())
            with self.assertRaises((ValueError,OSError)):analyze_selection([f],out,.1,1)
if __name__=='__main__':unittest.main()
