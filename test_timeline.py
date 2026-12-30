import tempfile,unittest,subprocess,sys,json
from pathlib import Path
from timeline import inspect_timeline
from timeline_cli import compare_clip
from test_seam_rgb import field
from build_zipapp import build
ROOT=Path(__file__).resolve().parent

def run(frames,intent="stable_light",timing=True):
    return inspect_timeline(frames,[i/8 for i in range(len(frames))] if timing else None,intent)

class TimelineUnit(unittest.TestCase):
    def test_one_step_localizes_frame(self):
        d=run([field(40,40,40)]*4+[field(90,90,90)]*4)
        self.assertIn("LUMA_JUMP_CANDIDATE",d["signals"])
        self.assertEqual(d["worst_luma_transition"]["to_frame"],4)
        self.assertEqual(d["worst_luma_transition"]["pts_seconds"],.5)
        self.assertEqual(d["oscillation_centers"],[])
    def test_alternating_flicker_not_hidden_by_baseline(self):
        d=run([field(v,v,v) for v in (30,50,30,50,30,50)])
        self.assertIn("LUMA_OSCILLATION_CANDIDATE",d["signals"])
        self.assertEqual(d["oscillation_centers"][0]["frame"],1)
    def test_gradual_gradient_not_jump(self):
        d=run([field(v,v,v) for v in range(30,58,2)])
        self.assertIn("LUMA_GRADUAL_DRIFT_CANDIDATE",d["signals"])
        self.assertNotIn("LUMA_JUMP_CANDIDATE",d["signals"])
        self.assertNotIn("LUMA_OSCILLATION_CANDIDATE",d["signals"])
    def test_chroma_same_luma(self):
        d=run([field(255,0,0)]*4+[field(0,131,0)]*4)
        self.assertIn("CHROMA_JUMP_CANDIDATE",d["signals"])
        self.assertNotIn("LUMA_JUMP_CANDIDATE",d["signals"])
    def test_chroma_oscillation_not_hidden_by_baseline(self):
        d=run([field(255,0,0),field(0,131,0)]*3)
        self.assertIn("CHROMA_OSCILLATION_CANDIDATE",d["signals"])
        self.assertNotIn("LUMA_OSCILLATION_CANDIDATE",d["signals"])
    def test_intent_never_approval(self):
        frames=[field(40,40,40)]*4+[field(90,90,90)]*4
        for intent,verdict in (("intentional_change","INTENTIONAL_CHANGE_REVIEW_ONLY"),("unknown","INTENT_UNSPECIFIED")):
            d=run(frames,intent)
            self.assertEqual(d["verdict"],verdict);self.assertFalse(d["automatic_approval"])
    def test_unknown_timing(self):
        d=run([field(18,18,18)]*4,timing=False)
        self.assertEqual(d["verdict"],"UNKNOWN_TIMING_REVIEW")
        self.assertIn("NATIVE_PRESENTATION_TIMING_UNKNOWN",d["unknown_reasons"])
        self.assertIsNone(d["worst_luma_transition"]["pts_seconds"])
    def test_noncoherent_change_uncertain(self):
        old=field(30,30,30)
        mixed=bytes((180,180,180))*1024+bytes((30,30,30))*3072
        d=run([old]*3+[mixed]*3)
        self.assertNotIn("LUMA_JUMP_CANDIDATE",d["signals"])
        self.assertEqual(d["verdict"],"UNKNOWN_CONTENT_CHANGE_REVIEW")
    def test_stable_no_approval(self):
        d=run([field(42,42,42)]*6)
        self.assertEqual(d["verdict"],"NO_LARGE_GLOBAL_CHANGE_MEASURED")
        self.assertFalse(d["automatic_approval"])
    def test_invalid_frame_cap_and_short(self):
        for frames in ([field(0,0,0)]*601,[field(0,0,0)]*2,[b"bad"]*3):
            with self.assertRaises(ValueError):run(frames)

class TimelineReal(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
    def tearDown(self):self.tmp.cleanup()
    def clip(self,name,frames,fps=8,mp4=False):
        target=self.root/name
        cmd=["ffmpeg","-v","error","-nostdin","-threads","1","-f","rawvideo","-pixel_format","rgb24",
             "-video_size","64x64","-framerate",str(fps),"-i","pipe:0","-an","-c:v","libx264" if mp4 else "ffv1"]
        if mp4:cmd+=["-pix_fmt","yuv420p","-crf","25"]
        proc=subprocess.run(cmd+[str(target)],input=b"".join(frames),capture_output=True,timeout=30)
        self.assertEqual(proc.returncode,0,proc.stderr.decode(errors="replace"));return target
    def invoke(self,*args,app=None):
        return subprocess.run([sys.executable,"-B",str(app or ROOT/"seam_cli.py"),"timeline",*map(str,args)],capture_output=True,timeout=60)
    def test_compressed_mp4_localizes_change(self):
        p=self.clip("compressed.mp4",[field(40,40,40)]*8+[field(95,95,95)]*8,mp4=True)
        r=self.invoke(p,"--intent","stable_light")
        self.assertEqual(r.returncode,0,r.stderr);d=json.loads(r.stdout)
        self.assertIn("LUMA_JUMP_CANDIDATE",d["signals"])
        self.assertEqual(d["worst_luma_transition"]["to_frame"],8)
        self.assertAlmostEqual(d["worst_luma_transition"]["pts_seconds"],1.0,places=3)
        self.assertEqual(d["timing_state"],"MEASURED_NATIVE_PTS")
        self.assertTrue(d["sampling"]["complete_clip"])
        self.assertEqual(len(d["timeline"]),15)
    def test_zipapp_gradient_and_intent(self):
        p=self.clip("grad.mkv",[field(v,v,v) for v in range(30,58,2)])
        app=build(self.root/"shotseam.pyz")
        r=self.invoke(p,"--intent","intentional_change",app=app)
        self.assertEqual(r.returncode,0,r.stderr);d=json.loads(r.stdout)
        self.assertIn("LUMA_GRADUAL_DRIFT_CANDIDATE",d["signals"])
        self.assertEqual(d["verdict"],"INTENTIONAL_CHANGE_REVIEW_ONLY")
    def test_actual_frame_cap_unknown(self):
        p=self.clip("too-long.mkv",[field(40,40,40)]*601,fps=30)
        r=self.invoke(p,"--intent","stable_light")
        self.assertEqual(r.returncode,2,r.stderr);d=json.loads(r.stdout)
        self.assertEqual(d["state"],"UNKNOWN");self.assertIn("frame cap",d["error"])
        self.assertFalse(d["automatic_approval"])
    def test_exact_native_frame_cap_accepted(self):
        p=self.clip("at-limit.mkv",[field(40,40,40)]*600,fps=30)
        d=compare_clip(p,"stable_light")
        self.assertEqual(d["native_frames"],600)
        self.assertEqual(len(d["timeline"]),599)
        self.assertEqual(d["verdict"],"NO_LARGE_GLOBAL_CHANGE_MEASURED")
    def test_timeline_corrupt_unknown(self):
        p=self.root/"invalid.mkv";p.write_bytes(b"bad")
        r=self.invoke(p);self.assertEqual(r.returncode,2)
        self.assertEqual(json.loads(r.stdout)["state"],"UNKNOWN")
if __name__=="__main__":unittest.main()
