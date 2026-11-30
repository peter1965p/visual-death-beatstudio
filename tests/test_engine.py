import tempfile
import unittest
from pathlib import Path

import numpy as np

from beatstudio import engine


class EngineTest(unittest.TestCase):
    def test_render_und_export(self):
        p = engine.Pattern(bpm=120)
        self.assertEqual(np.abs(engine.render(p)).max(), 0)
        p.spuren["Kick"].schritte[0] = True
        a = engine.render(p, takte=2)
        self.assertEqual(a.size, engine.schritt_samples(120) * 32)
        self.assertTrue(0 < np.abs(a).max() <= 1)
        with tempfile.TemporaryDirectory() as d:
            engine.mp3_schreiben(Path(d, "a.mp3"), a)
            self.assertGreater(Path(d, "a.mp3").stat().st_size, 1000)
            p.speichern(Path(d, "a.json"))
            self.assertEqual(engine.Pattern.laden(Path(d, "a.json")), p)


if __name__ == "__main__":
    unittest.main()
