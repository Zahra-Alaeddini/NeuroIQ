import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PIL import Image, ImageDraw
from app.image_pipeline import inspect_image
from app.normative import parse_normative_csv, compare, NormativeError
from app.knowledge import retrieve, NORMATIVE_SOURCES
from app.advanced import electrode_match, fit_legend_calibration, grouped_benchmark
from app.audit import append_audit, verify_audit

class NeuroIQCoreTests(unittest.TestCase):
    def test_image_type_candidate_from_visible_band_and_power_label(self):
        image=Image.new('RGB',(640,480),'white')
        ImageDraw.Draw(image).text((20,20),'Alpha Power -2 0 +2 uV',fill='black')
        self.assertEqual(inspect_image(image)['image_type_candidate'],'scalp_topography')

    def test_normative_z_score_and_exact_metadata(self):
        raw=b'feature,age_min,age_max,sex,condition,montage,reference,mean,sd,n,source,version\nalpha,20,29,female,eyes_closed,10-20,linked_ears,10,2,100,TestRef,1\n'
        rows=parse_normative_csv(raw)
        self.assertEqual(compare(14,'alpha',25,'female','eyes_closed','10-20','linked_ears',rows)['z_score'],2.0)
        with self.assertRaises(NormativeError):
            compare(14,'alpha',25,'female','eyes_open','10-20','linked_ears',rows)

    def test_electrode_matching_uses_standard_aliases_and_coordinates(self):
        result=electrode_match(["T3","Fp1","Cz"])
        mapped={x.get("canonical") for x in result["matches"]}
        self.assertEqual(mapped,{"T7","Fp1","Cz"})
        self.assertIn("standard_xy",result["matches"][0])

    def test_legend_calibration_requires_valid_fit(self):
        anchors=[{"rgb":[0,0,0],"value":0},{"rgb":[255,0,0],"value":1},{"rgb":[0,255,0],"value":2},{"rgb":[0,0,255],"value":3},{"rgb":[255,255,255],"value":6}]
        result=fit_legend_calibration(anchors)
        self.assertGreaterEqual(result["r_squared"],.90)
        self.assertGreaterEqual(result["leave_one_out_r_squared"],.90)
        with self.assertRaises(ValueError): fit_legend_calibration(anchors[:3])

    def test_device_benchmark_reports_vision_and_ocr_separately(self):
        record={"device":"Device-A","vision":{"electrode_labels":["Fp1"],"frequency_bands":["Alpha"],"image_type":"scalp_topography"},"ocr":{"electrode_labels":["Fp1","Cz"],"frequency_bands":["Alpha"],"image_type":"scalp_topography"},"gold":{"electrode_labels":["Fp1"],"frequency_bands":["Alpha"],"image_type":"scalp_topography"}}
        result=grouped_benchmark([record])
        self.assertEqual(result["by_device"]["Device-A"]["vision"]["metrics"]["electrode_labels"]["f1"],1.0)
        self.assertEqual(result["by_device"]["Device-A"]["ocr"]["metrics"]["electrode_labels"]["precision"],.5)

    def test_audit_log_hash_chain_links_events(self):
        import tempfile, json
        with tempfile.TemporaryDirectory() as tmp:
            first=append_audit(Path(tmp),"case_created","case-1")
            second=append_audit(Path(tmp),"case_reviewed","case-1")
            self.assertEqual(second["previous_hash"],first["hash"])
            events=[json.loads(x) for x in (Path(tmp)/"audit.jsonl").read_text().splitlines()]
            self.assertEqual(len(events),2)
            self.assertTrue(verify_audit(Path(tmp))["valid"])
            events[0]["action"]="tampered"
            (Path(tmp)/"audit.jsonl").write_text("\n".join(json.dumps(x) for x in events))
            self.assertFalse(verify_audit(Path(tmp))["valid"])

    def test_knowledge_retrieval_returns_cited_document(self):
        docs=retrieve('normative database age sex')
        self.assertTrue(docs)
        self.assertTrue(docs[0]['url'].startswith('https://'))
        self.assertGreaterEqual(len(NORMATIVE_SOURCES), 3)

if __name__=='__main__': unittest.main()
