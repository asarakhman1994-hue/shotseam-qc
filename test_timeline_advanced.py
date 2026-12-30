import math,tempfile,subprocess,sys,json,unittest
from pathlib import Path
from timeline import inspect_timeline
from test_seam_rgb import field
ROOT=Path(__file__).resolve().parent

def run(frames,fps=24,intent="stable_light",times=None):
    return inspect_timeline(frames,times if times is not None else [i/fps for i in range(len(frames))],intent)
def gray(v):return field(v,v,v)

class AdvancedTests(unittest.TestCase):
    def test_sine_find_global_frequency(self):
        frames=[gray(round(100+10*math.sin(2*math.pi*1.5*i/24))) for i in range(120)]
        d=run(frames)
        evidence=[f for f in d["advanced_temporal"]["periodic_findings"] if f["scope"]=="GLOBAL" and f["channel"]=="LUMA"]
        self.assertTrue(evidence);self.assertAlmostEqual(evidence[0]["frequency_hz"],1.5,delta=.15)
        self.assertAlmostEqual(evidence[0]["last_pts_seconds"],119/24)
        self.assertFalse(d["automatic_approval"])
    def test_quantized_window_trend(self):
        d=run([gray(80+round(22*i/95)) for i in range(96)])
        e=d["advanced_temporal"]["window_trends"]
        self.assertTrue(any(x["signal"]=="LUMA_GRADUAL_DRIFT_CANDIDATE" and x["method"]=="WINDOW_MEDIAN_THEIL_SEN" for x in e))
        self.assertNotIn("LUMA_OSCILLATION_CANDIDATE",d["signals"])
    def test_small_local_sample_alternation_has_no_hz_claim(self):
        frames=[]
        for i in range(40):
            frame=bytearray(gray(90))
            if i%2:
                for y in range(16,32):
                    for x in range(16,32):frame[(y*64+x)*3:(y*64+x)*3+3]=bytes((117,117,117))
            frames.append(bytes(frame))
        d=run(frames);e=d["advanced_temporal"]["periodic_findings"]
        self.assertTrue(any(f["scope"]=="TILE" and f["tile_xyxy"]==(16,16,32,32) and f["mode"]=="SAMPLE_ALTERNATING" and f["frequency_hz"] is None for f in e))
        self.assertFalse(any(f["scope"]=="GLOBAL" for f in e))
    def test_temporal_insufficient_unknown(self):
        d=run([gray(80)]*4)
        self.assertEqual(d["advanced_temporal"]["periodicity_state"],"UNKNOWN_INSUFFICIENT_DURATION")
        self.assertEqual(d["advanced_temporal"]["trend_state"],"UNKNOWN_INSUFFICIENT_DURATION")
        self.assertFalse(d["automatic_approval"])
    def test_irregular_pts_unknown(self):
        frames=[gray(90)]*18
        ts=[i/24+(0.02 if i%2 else 0) for i in range(len(frames))]
        d=run(frames,times=ts)
        self.assertEqual(d["advanced_temporal"]["periodicity_state"],"UNKNOWN_IRREGULAR_PTS")
        self.assertEqual(d["advanced_temporal"]["periodic_findings"],[])
    def test_jump_does_not_infer_sine(self):
        d=run([gray(70)]*36+[gray(100)]*36)
        self.assertEqual(d["advanced_temporal"]["periodicity_state"],"UNKNOWN_CUT_OR_JUMP")
        self.assertFalse(d["advanced_temporal"]["periodic_findings"])
        self.assertIn("LUMA_JUMP_CANDIDATE",d["signals"])
    def test_equal_average_hard_content_transition_unknown(self):
        f=bytes((45,45,45))*2048+bytes((155,155,155))*2048
        g=bytes((155,155,155))*2048+bytes((45,45,45))*2048
        d=run([f]*40+[g]*40)
        a=d["advanced_temporal"]
        self.assertEqual(a["periodicity_state"],"UNKNOWN_CUT_OR_CONTENT_TRANSITION")
        self.assertFalse(a["periodic_findings"])
        self.assertEqual(d["verdict"],"UNKNOWN_CONTENT_CHANGE_REVIEW")
    def test_motion_ambiguity_no_local_claim(self):
        frames=[]
        # Periodic local average produced by a moving black/white border, not a uniform shift.
        for i in range(96):
            cx=24+round(5*math.sin(2*math.pi*2*i/24))
            frame=bytearray(gray(75))
            for y in range(16,32):
                for x in range(cx,cx+8):frame[(y*64+x)*3:(y*64+x)*3+3]=bytes((180,180,180))
            frames.append(bytes(frame))
        d=run(frames)
        self.assertFalse(d["advanced_temporal"]["periodic_findings"])
        self.assertTrue(d["advanced_temporal"]["ambiguous_findings"])
    def test_intent_preserved(self):
        frames=[gray(round(100+10*math.sin(2*math.pi*1.5*i/24))) for i in range(120)]
        for intent,verdict in [("intentional_change","INTENTIONAL_CHANGE_REVIEW_ONLY"),("unknown","INTENT_UNSPECIFIED")]:
            d=run(frames,intent=intent);self.assertEqual(d["verdict"],verdict);self.assertFalse(d["automatic_approval"])
    def test_nonperiodic_pulse_not_sine(self):
        frames=[gray(round(80+15*math.exp(-((i-60)/17)**2))) for i in range(120)]
        d=run(frames)
        self.assertFalse(d["advanced_temporal"]["periodic_findings"])
    def test_declared_band_respects_nyquist(self):
        frames=[gray(round(95+10*math.sin(2*math.pi*.8*i/4))) for i in range(40)]
        d=run(frames,fps=4);a=d["advanced_temporal"]
        self.assertLess(a["frequency_band_measured_hz"][1],2)
        self.assertTrue(any(f["frequency_hz"] is not None and abs(f["frequency_hz"]-.8)<.15 for f in a["periodic_findings"]))

class AdvancedEntrypoint(unittest.TestCase):
    def test_real_compressed_sinusoid_localized_frequency(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"test.mp4"
            frames=[gray(round(95+11*math.sin(2*math.pi*2.5*i/25))) for i in range(100)]
            proc=subprocess.run(["ffmpeg","-v","error","-nostdin","-threads","1","-f","rawvideo","-pixel_format","rgb24","-video_size","64x64","-framerate","25","-i","pipe:0","-an","-c:v","libx264","-crf","25","-pix_fmt","yuv420p",str(p)],input=b"".join(frames),capture_output=True,timeout=30)
            self.assertEqual(proc.returncode,0,proc.stderr)
            proc=subprocess.run([sys.executable,"-B",str(ROOT/"seam_cli.py"),"timeline",str(p),"--intent","stable_light"],capture_output=True,timeout=60)
            self.assertEqual(proc.returncode,0,proc.stderr)
            d=json.loads(proc.stdout);self.assertEqual(d["schema"],"shotseam-timeline-0.2")
            f=[f for f in d["advanced_temporal"]["periodic_findings"] if f["scope"]=="GLOBAL" and f["channel"]=="LUMA"]
            self.assertTrue(f);self.assertAlmostEqual(f[0]["frequency_hz"],2.5,delta=.15)
if __name__=="__main__":unittest.main()
