"""No network, login or Onshape document required. Run python -m unittest."""
import os
import unittest
import tempfile
from pathlib import Path
from unittest.mock import Mock,patch
os.environ.setdefault('ONSHAPE_PERSONAL_OWNER','a'*24)
from configure import extract
from scope import ids,assert_target,personal_links
from session import BASE,START
from geometry import inspect_step
from worker import SUPPORTED
from server import SCHEMAS,run

class LocalTest(unittest.TestCase):
    def test_ownership(self):
        self.assertEqual(extract(START),'a'*24)
        for link in [START.replace('resourceuserowner','company'),START.replace('cad.onshape.com','example.com')]:
            with self.assertRaises(ValueError):extract(link)
        with self.assertRaises(ValueError):ids('https://wrong.invalid/documents/'+'f'*24)
        p=Mock(url=BASE+'/documents/'+'a'*24+'/w/'+'b'*24)
        with self.assertRaises(ValueError):assert_target(p,{'workspaceId':'c'*24})
        with self.assertRaises(ValueError):personal_links(p)
    def test_no_fallback(self):
        with patch('worker.session') as s:
            for args in ['frc-Team-1234','1234 classroom','FRC1234','FRC Team 1234']:
                with self.assertRaises(ValueError):run('search_documents',{'query':args})
            with self.assertRaises(ValueError):run('unimplemented',{})
            s.assert_not_called()
    def test_registry(self):
        self.assertEqual(49,len(SCHEMAS))
        self.assertTrue(set(SUPPORTED).issubset(SCHEMAS))
    def test_geometry(self):
        import cadquery as cq
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'pair.step'
            first=cq.Workplane("XY").box(10,10,10).val()
            second=first.translate((15,0,0))
            cq.exporters.export(cq.Compound.makeCompound([first,second]),str(p))
            self.assertEqual(inspect_step(p,'get_bounding_box',{})['maxMm'],[20,5,5])
            self.assertEqual(inspect_step(p,'check_assembly_interference',{})['overlaps'],[])
            data=inspect_step(p,'get_body_details',{})['bodies'][0]
            self.assertEqual(len(data['faces']),6)
            self.assertEqual(len(data['edges']),12)
            f=inspect_step(p,'get_face_coordinate_system',{'instanceId':data['id'],'faceId':data['faces'][0]['id']})
            self.assertIn('z',f['frame'])
            cq.exporters.export(cq.Compound.makeCompound([first,second.translate((-10,0,0))]),str(p))
            self.assertAlmostEqual(inspect_step(p,'check_assembly_interference',{})['overlaps'][0]['volumeMm3'],500)
if __name__=='__main__':unittest.main()
