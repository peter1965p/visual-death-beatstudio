"""Oberfläche ohne sichtbares Fenster: Sie darf beim Rechnen und Zeichnen nicht einfrieren."""
import os
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from beatstudio import ui
from beatstudio.song import Clip


class UiTest(unittest.TestCase):
    def test_bleibt_bedienbar(self):
        app = QApplication.instance() or QApplication([])
        f = ui.Fenster()
        f.show()
        for spur, kat in enumerate(("Drums", "Percussion", "Bass", "Melodie", "Pads", "Chor", "FX")):
            for start in range(0, 64, 4):
                f.song.setzen(Clip(spur, start, 4, f"House/{kat}/0"))
        f.song.kanaele[5].hall = 0.6
        start = time.perf_counter()
        f.neu()
        self.assertLess(time.perf_counter() - start, 0.5)
        pause, zuletzt, ende = 0, time.perf_counter(), time.perf_counter() + 90
        while f.rechnet and time.perf_counter() < ende:
            app.processEvents()
            time.sleep(0.005)
            jetzt = time.perf_counter()
            pause, zuletzt = max(pause, jetzt - zuletzt), jetzt
        self.assertFalse(f.rechnet)
        self.assertEqual(len(f.daten), len(f.audio) * 4)
        start = time.perf_counter()
        for i in range(50):
            f.playlist.zeiger_setzen(i / 10)
            app.processEvents()
        bild = (time.perf_counter() - start) / 50
        print(f"\nlängste Pause {pause * 1000:.0f} ms, Zeiger-Bild {bild * 1000:.1f} ms")
        self.assertLess(pause, 1.0)
        self.assertLess(bild, 0.02)
        f.close()


if __name__ == "__main__":
    unittest.main()
