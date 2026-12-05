import shutil
import unittest
import warnings

import numpy as np

from beatstudio.gesang import singen, pw
from beatstudio.sounds import RATE


@unittest.skipUnless(shutil.which("espeak-ng"), "espeak-ng fehlt")
class GesangTest(unittest.TestCase):
    def test_silben_treffen_die_toene(self):
        silben = [(l, [(m, 2)]) for l, m in (("sl'i:p", 74), ("p'i:s", 76), ("n'aIt", 64), ("h'E", 77),
                                              ("m'aIld", 64), ("br'aIt", 67), ("s'aI", 60))]
        a = singen(silben, 90)
        self.assertLessEqual(np.abs(a).max(), 1)
        f0, t = pw.harvest(np.ascontiguousarray(a), RATE, frame_period=10)
        zeit = 0
        for laute, [(midi, d)] in silben:
            w = f0[(t >= (zeit + d * 0.25) * 60 / 90) & (t < (zeit + d * 0.65) * 60 / 90)]
            zeit += d
            self.assertGreater((w > 0).mean(), 0.8, laute)
            cent = 1200 * np.log2(np.median(w[w > 0]) / (440 * 2 ** ((midi - 69) / 12)))
            self.assertLess(abs(cent), 50, laute)


if __name__ == "__main__":
    unittest.main()
