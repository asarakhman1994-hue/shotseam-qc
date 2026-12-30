from pathlib import Path
import tempfile,unittest,subprocess
from seam_rgb_cli import compare_native,sample_native
from seam_cli import local_clip,_reject_path
from test_seam_rgb import field,square
class TestRGBDecode(unittest.TestCase):
 def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
 def tearDown(self):self.tmp.cleanup()
 def clip(self,name,frames,fps=8):
    p=self.root/(name+".mkv")
    r=subprocess.run(["ffmpeg","-v","error","-nostdin","-threads","1","-f","rawvideo","-pixel_format","rgb24","-video_size","64x64","-framerate",str(fps),"-i","pipe:0","-an","-c:v","ffv1",str(p)],input=b"".join(frames),capture_output=True,timeout=15)
    self.assertEqual(r.returncode,0,r.stderr.decode(errors="replace"));return p
 def test_color_only_real(self):
    a=self.clip("left",[field(255,0,0)]*16);b=self.clip("right",[field(0,131,0)]*16)
    d=compare_native(a,b,"continuous");self.assertIn("CHROMA_DISCONTINUITY",d["flags"]);self.assertNotIn("LUMA_DISCONTINUITY",d["flags"]);self.assertFalse(d["automatic_approval"])
 def test_actual_edge_frames(self):
    fs=[field(i*7,50,80) for i in range(16)]
    p=self.clip("edge",fs)
    a,aa=sample_native(p,"start");b,bb=sample_native(p,"end")
    self.assertEqual(a[0],fs[0]);self.assertEqual(b[-1],fs[-1]);self.assertEqual(aa["sampling"],"native_passthrough")
 def test_low_fps_no_resampled_duplicates(self):
    fs=[field(20+i*9,70,100) for i in range(8)]
    p=self.clip("edge",fs,fps=4);a,_=sample_native(p,"start");b,_=sample_native(p,"end")
    self.assertEqual(len(a),3);self.assertEqual(len(b),3);self.assertEqual(len(set(a)),len(a));self.assertEqual(len(set(b)),len(b))
 def test_actual_smooth_motion(self):
    a=self.clip("left",[square(12+i) for i in range(16)])
    b=self.clip("right",[square(28+i) for i in range(16)])
    d=compare_native(a,b,"continuous");self.assertEqual(d["verdict"],"NO_LARGE_MEASURED_CHANGE")
 def test_intentional_cut_remains_review_only(self):
    a=self.clip("left",[field(255,0,0)]*16);b=self.clip("right",[field(0,131,0)]*16)
    self.assertEqual(compare_native(a,b,"intentional_cut")["verdict"],"INTENTIONAL_CUT_REVIEW_ONLY")
 def test_differing_cadence_withholds_translation_claim(self):
    a=self.clip("left",[square(24)]*16,fps=8);b=self.clip("right",[square(32)]*8,fps=4)
    d=compare_native(a,b,"continuous")
    self.assertFalse(d["sampling"]["translation_timing_compatible"]);self.assertIsNone(d["translation"]["candidate"]);self.assertNotIn("EXCESS_TRANSLATION",d["flags"])
    self.assertEqual(d["sampling"]["before"]["timing"]["state"],"STABLE_NATIVE_INTERVALS")
    self.assertAlmostEqual(d["sampling"]["before"]["timing"]["median_seconds"],.125,places=3)
    self.assertAlmostEqual(d["sampling"]["after"]["timing"]["median_seconds"],.250,places=3)
 def test_network_path_rejected_preflight(self):
    for text in (r"\\server\share\secret.mkv","//server/share/test.mp4","https://example.test/a.mp4","file://remote/a.mkv"):
        with self.subTest(text=text),self.assertRaises(ValueError):_reject_path(text)
if __name__=="__main__":unittest.main()

