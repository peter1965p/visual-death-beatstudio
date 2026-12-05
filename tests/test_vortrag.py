import json
import shutil
import tempfile
import unittest
import warnings

import numpy as np

from beatstudio import vortrag
from beatstudio.song import Song, render


class VortragTest(unittest.TestCase):
    def test_silben_teilen(self):
        self.assertEqual(vortrag.teilen("n_'a_x_t_s"), ["n'axts"])
        self.assertEqual(vortrag.teilen("a_l_'aI_n"), ["a", "l'aIn"])
        self.assertEqual(vortrag.teilen("h_'O_f_n_U_N"), ["h'Of", "nUN"])
        self.assertEqual(vortrag.teilen("ts_u:_R_'y_k"), ["tsu:", "R'yk"])
        self.assertEqual(vortrag.teilen("\n"), [])

    def test_akkorde(self):
        self.assertEqual(vortrag.akkord("C"), (48, 52, 55))
        self.assertEqual(vortrag.akkord("F#m"), (54, 57, 61))
        self.assertEqual(vortrag.akkord("G7"), (55, 59, 62, 65))
        self.assertEqual(vortrag.akkord("???"), (48, 52, 55))

    def test_antwort_wird_angeglichen(self):
        zeilen = [[("allein", ["a", "l'aIn"])]]
        antwort = "Hier: " + json.dumps({"bpm": 999, "takt": 4, "begleitung": "Quatsch", "zeilen": [
            {"noten": [[[200, 1]]], "akkorde": [], "chor": True}]})
        p = vortrag.partitur(antwort, zeilen)
        self.assertEqual((p["bpm"], p["begleitung"], len(p["zeilen"][0]["silben"])), (180, "Ruhig", 2))
        self.assertEqual(p["zeilen"][0]["pause"], 2)
        with self.assertRaises(ValueError):
            vortrag.partitur("kein JSON", zeilen)

    @unittest.skipUnless(shutil.which("espeak-ng"), "espeak-ng fehlt")
    def test_deutscher_text_bis_zum_song(self):
        zeilen = vortrag.silben("Die Nacht ist still,\n\nein Licht erwacht.", "de")
        self.assertEqual(len(zeilen), 2)
        noten = [{"noten": [[[67, 1]]] * 8, "pause": 0, "akkorde": ["Am"], "chor": i == 1} for i in range(2)]
        p = vortrag.partitur(json.dumps({"bpm": 100, "begleitung": "House", "zeilen": noten}), zeilen)
        with tempfile.TemporaryDirectory() as d, warnings.catch_warnings():
            warnings.simplefilter("ignore")
            projekt = vortrag.erzeugen(p, "Mann", "im Refrain", "de", d, lambda _: None)
            s = Song.laden(projekt)
            self.assertEqual([k.name for k in s.kanaele[:3]], ["Solo", "Chor", "Begleitung"])
            self.assertGreater(np.abs(render(s)).max(), 0.1)


if __name__ == "__main__":
    unittest.main()
