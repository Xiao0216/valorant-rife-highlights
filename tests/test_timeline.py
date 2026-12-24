import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills" /
                       "valorant-rife-highlights" / "scripts"))
from render import timeline, sound


class TimelineTests(unittest.TestCase):
    def test_duration_and_audio(self):
        for fps, speed, extra in ((60, 0.25, 38), (60, 0.5, 16), (30, 0.5, 18)):
            with self.subTest(fps=fps, speed=speed):
                steps, windows = timeline(10, fps * 2, fps, [(11, speed)])
                self.assertEqual(sum(steps), 8 * fps)
                self.assertEqual(len(steps), 120 + extra)
                self.assertEqual(steps, steps[::-1])
                self.assertEqual(len(windows), 1)
                self.assertEqual(len(sound(dict(audio=False, steps=steps), True)),
                                 len(steps) * 800 * 2 * 4)

    def test_hfr_grid(self):
        for fps in (30, 60):
            steps, _ = timeline(0, fps * 3, fps, [(1, 0.5), (2, 0.5)])
            for hz in (60, 120):
                self.assertEqual(sum(t * 120 // hz for t in steps) * (hz // 60), fps * 3 * 8)
                self.assertEqual(steps[0], fps // 15)

    def test_reject_invalid(self):
        for marks in ([(0, 0.5)], [(1, 0.5), (1.1, 0.5)], [(1, 0.25)]):
            with self.assertRaises(ValueError):
                timeline(0, 60, 30, marks)


if __name__ == "__main__":
    unittest.main()
