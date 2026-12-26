import sys
import time
import unittest

if sys.platform != "win32":
    raise unittest.SkipTest("Windows only")

from gpp.hid import PadHub, XState, compass, scale, xinput_raw


class HidTest(unittest.TestCase):
    def test_scale(self):
        self.assertEqual(scale(0, 0, 255, 8), -1)
        self.assertEqual(scale(255, 0, 255, 8), 1)
        self.assertLess(abs(scale(127, 0, 255, 8)), 0.01)
        self.assertEqual(scale(0xFFFF, 0, -1, 16), 1)         # maximum declared as -1
        self.assertEqual(scale(0x80, -128, 127, 8), -1)       # signed reading
        self.assertEqual(scale(0x7F, -128, 127, 8), 1)

    def test_compass(self):
        self.assertEqual([compass(i, 0, 7) for i in (0, 2, 4, 6)], [(0, 1), (1, 0), (0, -1), (-1, 0)])
        self.assertEqual(compass(1, 0, 7), (1, 1))
        self.assertEqual(compass(15, 0, 7), (0, 0))
        self.assertEqual(compass(0, 1, 8), (0, 0))
        self.assertEqual(compass(1, 1, 8), (0, 1))
        self.assertEqual(compass(1, 0, 3), (1, 0))

    def test_xinput(self):
        raw = xinput_raw(XState(0, 0x1000 | 0x0001 | 0x0004, 255, 0, 32767, 32767, -32768, 0))
        self.assertTrue(raw.buttons[0])
        self.assertEqual(sum(raw.buttons), 1)
        self.assertEqual(raw.hats, ((-1, 1),))
        self.assertEqual(raw.axes, (1.0, -1.0, -1.0, 0.0, 1.0, 0.0))

    def test_motion_is_collected_between_reads(self):
        """A stick and a jump that both happen between two frames are told apart."""
        import threading
        from gpp.hid import HidPad
        from gpp.pad import Raw, motion
        pad = HidPad.__new__(HidPad)
        pad.lock = threading.Lock()
        pad.raw = Raw(axes=(0.0, 0.0), roles=("ls_x", "ls_y"))
        pad.news = {who: (set(), set(), set()) for who in ("app", "drive")}
        for axes in ((0.5, 1.0), (1.0, 1.0), (0.4, 0.0), (0.0, 0.0)):
            soft, hard = motion(pad.raw.axes, axes)
            for news in pad.news.values():
                news[1].update(soft)
                news[2].update(hard)
            pad.raw = Raw(axes=axes, roles=pad.raw.roles)
        got = pad.read()
        self.assertEqual((got.axes, got.soft, got.hard), ((0.0, 0.0), {0}, {1}))
        self.assertEqual((pad.read().soft, pad.read().hard), (frozenset(), frozenset()))
        self.assertEqual(pad.read("drive").soft, {0})  # the other reader has its own copy

    def test_hub_opens_and_closes(self):
        for _ in range(3):  # also with whatever is plugged in now
            hub = PadHub()
            time.sleep(0.1)
            for pad in hub.poll():
                self.assertTrue(pad.name)
                self.assertTrue(all(-1 <= a <= 1 for a in pad.raw.axes))
            hub.close()
        self.assertFalse(hub.pads)


if __name__ == "__main__":
    unittest.main()
