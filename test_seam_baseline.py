import unittest
from seam_baseline import inspect,PIXELS
def field(n):return bytes([n])*PIXELS
def moving(x):
    f=bytearray([20]*PIXELS)
    for y in range(24,40):
        for j in range(x,x+14): f[y*64+j]=220
    return bytes(f)
class Tests(unittest.TestCase):
    def test_smooth(self):
        r=inspect([moving(x) for x in (4,5,6)],[moving(x) for x in (7,8,9)],"continuous")
        self.assertEqual(r["verdict"],"NO_LARGE_LUMA_JUMP_MEASURED");self.assertFalse(r["automatic_approval"])
    def test_jump(self):
        r=inspect([field(20),field(21)],[field(210),field(211)],"continuous")
        self.assertEqual(r["verdict"],"REVIEW_RECOMMENDED");self.assertTrue(r["large_luma_jump"])
    def test_intentional_cut(self):
        r=inspect([field(20),field(21)],[field(210),field(211)],"intentional_cut")
        self.assertEqual(r["verdict"],"INTENTIONAL_CUT_REVIEW_ONLY")
    def test_intent_unknown(self):
        self.assertEqual(inspect([field(20),field(20)],[field(20),field(20)])["verdict"],"INTENT_UNSPECIFIED")
    def test_freeze_is_warning_not_approval(self):
        r=inspect([field(100),field(100)],[field(100),field(100)],"continuous")
        self.assertTrue(r["repeated_boundary_candidate"]);self.assertEqual(r["verdict"],"REVIEW_RECOMMENDED")
    def test_single_shared_frame(self):
        r=inspect([field(100),field(110)],[field(110),field(120)],"continuous")
        self.assertTrue(r["identical_boundary"]);self.assertFalse(r["repeated_boundary_candidate"])
    def test_invalid_frame(self):
        with self.assertRaises(ValueError):inspect([b"",b""],[field(0),field(0)],"continuous")
    def test_invalid_intent(self):
        with self.assertRaises(ValueError):inspect([field(0),field(0)],[field(0),field(0)],"approve")
    def test_no_external_action(self):
        r=inspect([field(10),field(20)],[field(50),field(60)],"continuous");self.assertEqual(r["external_actions"],0);self.assertFalse(r["automatic_trim"])
if __name__=="__main__":unittest.main()

