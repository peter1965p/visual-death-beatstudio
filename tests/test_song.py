import tempfile
import unittest
from pathlib import Path

import numpy as np

from beatstudio import engine, loops, song
from beatstudio.song import Clip, Song


class SongTest(unittest.TestCase):
    def test_alle_loops_klingen_und_passen(self):
        for l in song.BIB.values():
            a = loops.erzeugen(l, l.bpm)
            self.assertEqual(a.size, round(44100 * 240 / l.bpm * l.takte), l.id)
            self.assertTrue(0.01 < np.abs(a).max() <= 1.0, l.id)

    def test_song_mischen_speichern_export(self):
        s = Song(bpm=120)
        s.patterns.append({"bpm": 120, "spuren": {"Kick": {"schritte": [True] + [False] * 15}}})
        s.setzen(Clip(0, 0, 4, "pattern:0"))
        s.setzen(Clip(0, 2, 2, "House/Drums/0"))
        s.setzen(Clip(1, 0, 2, "Trap/Bass/1"))
        self.assertEqual(len(s.clips), 2)  # Überlappung ersetzt
        s.kanaele[1].pan, s.kanaele[1].echo, s.kanaele[1].hall = -1, 0.5, 0.5
        a = song.render(s)
        self.assertEqual(a.shape, (44100 * 2 * 4, 2))
        self.assertTrue(0 < np.abs(a).max() <= 1)
        s.kanaele[0].mute = True
        self.assertLess(np.abs(song.render(s)[:, 1]).max(), np.abs(a[:, 1]).max())
        with tempfile.TemporaryDirectory() as d:
            song.exportieren(Path(d, "x.wav"), a)
            s.setzen(Clip(2, 0, s.laenge(f"datei:{d}/x.wav"), f"datei:{d}/x.wav"))
            song.render(s)
            song.exportieren(Path(d, "x.mp3"), a)
            s.speichern(Path(d, "s.vdbs"))
            self.assertEqual(Song.laden(Path(d, "s.vdbs")), s)


if __name__ == "__main__":
    unittest.main()
