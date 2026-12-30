import unittest
from seam_rgb import inspect_rgb,estimate_shift,split,RGB_BYTES
from seam_baseline import PIXELS
def field(r,g,b):return bytes((r,g,b))*PIXELS
def square(cx=32,cy=32,size=14,color=(220,180,60)):
    frame=bytearray(field(18,18,18));half=size//2
    for y in range(cy-half,cy+half):
        for x in range(cx-half,cx+half):
            if 0<=x<64 and 0<=y<64:frame[3*(y*64+x):3*(y*64+x)+3]=bytes(color)
    # asymmetric contrasting interior creates non-ambiguous registration
    for y in range(cy-half+2,cy-half+5):
        for x in range(cx-half+2,cx-half+6):
            if 0<=x<64 and 0<=y<64:frame[3*(y*64+x):3*(y*64+x)+3]=bytes((55,65,215))
    return bytes(frame)
class RGBTests(unittest.TestCase):
    def test_equal_luma_chroma_cut(self):
        a,b=field(255,0,0),field(0,131,0)
        self.assertLess(abs(split(a)[0][0]-split(b)[0][0]),3)
        r=inspect_rgb([a,a],[b,b],"continuous")
        self.assertIn("CHROMA_DISCONTINUITY",r["flags"]);self.assertNotIn("LUMA_DISCONTINUITY",r["flags"]);self.assertFalse(r["identical_boundary"])
    def test_color_drift_uses_context(self):
        before=[field(100+i*9,70,100-i*9) for i in range(3)]
        after=[field(127+i*9,70,73-i*9) for i in range(3)]
        self.assertNotIn("CHROMA_DISCONTINUITY",inspect_rgb(before,after,"continuous")["flags"])
    def test_low_texture_unknown(self):
        r=inspect_rgb([field(40,40,40),field(41,41,41)],[field(42,42,42),field(43,43,43)],"continuous")
        self.assertIsNone(r["translation"]["candidate"]);self.assertIsNone(r["edge_spread"]["candidate"]);self.assertFalse(r["automatic_approval"])
    def test_smooth_translation(self):
        before=[square(x) for x in (24,26,28)];after=[square(x) for x in (30,32,34)]
        d=inspect_rgb(before,after,"continuous")
        self.assertEqual(d["translation"]["seam"]["state"],"MEASURED");self.assertFalse(d["translation"]["candidate"])
        self.assertEqual(d["verdict"],"NO_LARGE_MEASURED_CHANGE")
    def test_unexpected_displacement(self):
        before=[square(x) for x in (24,24,24)];after=[square(x) for x in (32,32,32)]
        d=inspect_rgb(before,after,"continuous")
        self.assertTrue(d["translation"]["candidate"]);self.assertIn("EXCESS_TRANSLATION",d["flags"])
    def test_scale_change_candidate(self):
        d=inspect_rgb([square(size=12)]*3,[square(size=24)]*3,"continuous")
        self.assertTrue(d["edge_spread"]["candidate"]);self.assertIn("EDGE_FIELD_SPREAD_CHANGE",d["flags"])
    def test_shared_hold(self):
        f=square();d=inspect_rgb([f,f],[f,f],"continuous")
        self.assertTrue(d["repeated_boundary_candidate"]);self.assertIn("REPEATED_BOUNDARY",d["flags"])
    def test_intentional_cut(self):
        d=inspect_rgb([field(255,0,0)]*2,[field(0,131,0)]*2,"intentional_cut")
        self.assertTrue(d["flags"]);self.assertEqual(d["verdict"],"INTENTIONAL_CUT_REVIEW_ONLY")
    def test_unknown_intent(self):
        d=inspect_rgb([square()]*2,[square()]*2);self.assertEqual(d["verdict"],"INTENT_UNSPECIFIED")
    def test_invalid_frame(self):
        with self.assertRaises(ValueError):inspect_rgb([b"bad"]*2,[square()]*2)
    def test_search_boundary_not_trusted(self):
        r=estimate_shift(split(square(cx=24))[0],split(square(cx=34))[0]);self.assertEqual(r["state"],"UNKNOWN_SEARCH_LIMIT")
    def test_no_external_action(self):
        d=inspect_rgb([square()]*2,[square()]*2,"continuous")
        self.assertEqual(d["external_actions"],0);self.assertFalse(d["automatic_approval"]);self.assertFalse(d["automatic_trim"])
if __name__=="__main__":unittest.main()

