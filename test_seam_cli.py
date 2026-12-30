from pathlib import Path
import tempfile,unittest,subprocess
from seam_cli import compare_files
from test_seam_baseline import field,moving
class TestDecode(unittest.TestCase):
 def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
 def tearDown(self):self.tmp.cleanup()
 def clip(self,name,frames):
  p=self.root/(name+".mkv")
  r=subprocess.run(["ffmpeg","-v","error","-nostdin","-threads","1","-f","rawvideo","-pixel_format","gray","-video_size","64x64","-framerate","8","-i","pipe:0","-an","-c:v","ffv1",str(p)],input=b"".join(frames),capture_output=True,timeout=15)
  self.assertEqual(r.returncode,0,r.stderr.decode(errors="replace"));return p
 def test_jump_and_cut(self):
  a=self.clip("left",[field(15+i) for i in range(16)]);b=self.clip("right",[field(220-i) for i in range(16)])
  self.assertEqual(compare_files(a,b,"continuous")["verdict"],"REVIEW_RECOMMENDED")
  self.assertEqual(compare_files(a,b,"intentional_cut")["verdict"],"INTENTIONAL_CUT_REVIEW_ONLY")
 def test_smooth(self):
  a=self.clip("left",[moving(i) for i in range(4,20)]);b=self.clip("right",[moving(i) for i in range(20,36)])
  d=compare_files(a,b,"continuous");self.assertEqual(d["verdict"],"NO_LARGE_LUMA_JUMP_MEASURED");self.assertGreaterEqual(d["before_samples"],2)
 def test_invalid_file(self):
  p=self.root/"invalid.mkv";p.write_bytes(b"not video")
  with self.assertRaises(ValueError):compare_files(p,p)
if __name__=="__main__":unittest.main()

