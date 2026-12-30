"""End-to-end tests use real FFmpeg clips and the public CLI."""
import json, subprocess, sys, tempfile, unittest, zipfile
from pathlib import Path
from unittest.mock import patch
from seam_cli import fingerprint,verify_unchanged,local_clip
from seam_rgb import inspect_rgb
from seam_rgb_cli import compare_native,sample_native
from build_zipapp import build,MODULES
from test_seam_rgb import square,field
ROOT=Path(__file__).resolve().parent
class EntryTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
    def tearDown(self):self.temp.cleanup()
    def clip(self,name,frames,width=64,height=64,fps=8):
        path=self.root/name
        p=subprocess.run(["ffmpeg","-v","error","-nostdin","-threads","1","-f","rawvideo","-pixel_format","rgb24","-video_size",f"{width}x{height}","-framerate",str(fps),"-i","pipe:0","-an","-c:v","ffv1",str(path)],input=b"".join(frames),capture_output=True,timeout=20)
        self.assertEqual(p.returncode,0,p.stderr.decode(errors="replace"));return path
    def invoke(self,script,*args):
        return subprocess.run([sys.executable,"-B",str(script),*map(str,args)],capture_output=True,timeout=40)
    def test_default_rgb_via_cli_unicode_path(self):
        a=self.clip("left clip \u00e1.mkv",[field(255,0,0)]*16)
        b=self.clip("right clip \u00f6.mkv",[field(0,131,0)]*16)
        r=self.invoke(ROOT/"seam_cli.py",a,b,"--intent","continuous")
        self.assertEqual(r.returncode,0,r.stderr);d=json.loads(r.stdout)
        self.assertEqual(d["schema"],"shotseam-rgb-0.3")
        self.assertIn("CHROMA_DISCONTINUITY",d["flags"]);self.assertFalse(d["automatic_approval"])
        self.assertNotIn(str(self.root),r.stdout.decode())
    def test_packaged_cli_same_result(self):
        a=self.clip("a.mkv",[square(12+i) for i in range(16)])
        b=self.clip("b.mkv",[square(28+i) for i in range(16)])
        app=build(self.root/"shotseam.pyz")
        with zipfile.ZipFile(app) as z:self.assertEqual(set(z.namelist()),set(MODULES)|{"__main__.py","LICENSE"})
        with zipfile.ZipFile(app) as z:self.assertEqual(z.read("LICENSE"),(ROOT/"LICENSE").read_bytes())
        direct=self.invoke(ROOT/"seam_cli.py",a,b,"--intent","continuous")
        packaged=self.invoke(app,a,b,"--intent","continuous")
        self.assertEqual(packaged.returncode,0,packaged.stderr)
        self.assertEqual(json.loads(direct.stdout),json.loads(packaged.stdout))
        self.assertEqual(self.invoke(app,"--version").stdout.strip(),b"0.3.0rc3")
    def test_low_fps_gray_no_interpolated_hold(self):
        a=self.clip("a.mkv",[field(i*7,60,60) for i in (0,1,2,3,4,5,6,7)],fps=4)
        b=self.clip("b.mkv",[field(i*7,60,60) for i in (7,8,9,10,11,12,13,14)],fps=4)
        r=self.invoke(ROOT/"seam_cli.py",a,b,"--intent","continuous","--profile","gray")
        self.assertEqual(r.returncode,0,r.stderr)
        d=json.loads(r.stdout);self.assertEqual(d["before_samples"],3);self.assertEqual(d["after_samples"],3)
        self.assertFalse(d["repeated_boundary_candidate"])
        self.assertTrue(d["identical_boundary"])
    def test_aspect_mismatch_unknown_geometry(self):
        a=self.clip("a.mkv",[square(24)]*16)
        b=self.clip("b.mkv",[bytes((50,50,50))*128*64]*16,width=128)
        d=compare_native(a,b,"continuous")
        self.assertFalse(d["sampling"]["geometry_compatible"])
        self.assertIn("DISPLAY_ASPECT_MISMATCH",d["flags"])
        self.assertIsNone(d["translation"]["candidate"]);self.assertIsNone(d["edge_spread"]["candidate"])
        self.assertEqual(d["measurement_coverage"]["translation"],"UNKNOWN")
    def test_missing_and_corrupt_file_error_no_path(self):
        corrupt=self.root/"corrupt.mkv";corrupt.write_bytes(b"not media")
        for p in (self.root/"missing.mkv",corrupt):
            with self.subTest(p=p):
                r=self.invoke(ROOT/"seam_cli.py",p,p)
                self.assertEqual(r.returncode,2)
                d=json.loads(r.stdout);self.assertEqual(d["state"],"UNKNOWN")
                self.assertFalse(d["automatic_approval"]);self.assertNotIn(str(self.root),r.stdout.decode())
    def test_change_during_inspection_detected(self):
        p=self.clip("a.mkv",[square(24)]*16)
        identity=fingerprint(p);p.write_bytes(p.read_bytes()+b"x")
        with self.assertRaisesRegex(ValueError,"changed"):verify_unchanged(p,identity)
    def test_comparison_detects_change_after_first_clip(self):
        a=self.clip("a.mkv",[square(24)]*16);b=self.clip("b.mkv",[square(32)]*16)
        def mutate(value,edge):
            result=sample_native(value,edge)
            if edge=="end":a.write_bytes(a.read_bytes()+b"x")
            return result
        with patch("seam_rgb_cli.sample_native",side_effect=mutate):
            with self.assertRaisesRegex(ValueError,"changed"):compare_native(a,b,"continuous")
    def test_mp4_long_audio_does_not_hide_video_tail(self):
        src=self.clip("src.mkv",[field(i*7,50,80) for i in range(16)])
        p=self.root/"long_audio.mp4"
        proc=subprocess.run(["ffmpeg","-v","error","-nostdin","-i",str(src),"-f","lavfi","-i","anullsrc=r=8000:cl=mono","-t","5","-map","0:v:0","-map","1:a:0","-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac",str(p)],capture_output=True,timeout=30)
        self.assertEqual(proc.returncode,0,proc.stderr.decode(errors="replace"))
        end,meta=sample_native(p,"end")
        self.assertEqual(meta["geometry"]["duration_source"],"video_stream")
        self.assertAlmostEqual(meta["geometry"]["duration_seconds"],2.0,places=2)
        self.assertGreater(end[-1][0],80)
    def test_mp4_delayed_video_start(self):
        src=self.clip("src.mkv",[field(i*7,50,80) for i in range(16)])
        p=self.root/"delayed_video.mp4"
        proc=subprocess.run(["ffmpeg","-v","error","-nostdin","-itsoffset","1.5","-i",str(src),"-f","lavfi","-i","anullsrc=r=8000:cl=mono","-t","5","-map","0:v:0","-map","1:a:0","-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac",str(p)],capture_output=True,timeout=30)
        self.assertEqual(proc.returncode,0,proc.stderr.decode(errors="replace"))
        first,metadata=sample_native(p,"start");last,_=sample_native(p,"end")
        self.assertAlmostEqual(metadata["geometry"]["video_start_offset_seconds"],1.5,places=2)
        self.assertLess(first[0][0],15);self.assertGreater(last[-1][0],80)
    def test_rotation_metadata_aspect(self):
        from seam_cli import probe_info
        fake={"format":{"duration":"2"},"streams":[{"width":128,"height":64,"duration":"2","sample_aspect_ratio":"1:1","side_data_list":[{"rotation":-90}]}]}
        with patch("seam_cli.run",return_value=json.dumps(fake).encode()):
            aspect=probe_info(Path("unused"))["display_aspect_ratio"]
        self.assertAlmostEqual(aspect,0.5)
    def test_geometry_unknown_is_never_pass(self):
        d=inspect_rgb([square()]*3,[square(size=24)]*3,"continuous",geometry_compatible=False)
        self.assertIn("DISPLAY_ASPECT_MISMATCH",d["flags"])
        self.assertEqual(d["verdict"],"REVIEW_RECOMMENDED");self.assertFalse(d["automatic_approval"])
if __name__=="__main__":unittest.main()
