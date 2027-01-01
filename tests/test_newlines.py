import hashlib,tempfile,unittest
from pathlib import Path
import ezdxf
from cad_preflight import inspect
from cutting_review import inspect_cutting

class NewlineTests(unittest.TestCase):
    def test_crlf_and_lf_equivalent(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'source.dxf';d=ezdxf.new('R2010');d.units=4
            d.modelspace().add_lwpolyline([(0,0),(10,0),(10,10),(0,10)],close=True);d.saveas(p)
            lf=p.read_bytes().replace(b'\r\n',b'\n')
            for raw in (lf,lf.replace(b'\n',b'\r\n')):
                p.write_bytes(raw)
                for reader in (inspect,inspect_cutting):
                    result=reader(p)
                    self.assertEqual(result['units'],'mm')
                    self.assertEqual(result['entity_counts'],{'LWPOLYLINE':1})
                    self.assertEqual(result['sha256'],hashlib.sha256(raw).hexdigest())
                    self.assertEqual(p.read_bytes(),raw)
if __name__=='__main__':unittest.main()
