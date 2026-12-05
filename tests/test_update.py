import json
import tempfile
import unittest
from pathlib import Path

from beatstudio import update


class Update(unittest.TestCase):
    def test_nur_neuere_version(self):
        antwort = lambda _: json.dumps({"tag_name": "v0.4.0", "assets": []}).encode()
        self.assertEqual(update.pruefen(antwort, "0.3.0")["version"], "v0.4.0")
        self.assertIsNone(update.pruefen(antwort, "0.4.0"))

    def test_falsche_pruefsumme_aendert_nichts(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "beatstudio").mkdir()
            with self.assertRaises(RuntimeError):
                update.paket_einspielen(b"kaputt", "0" * 64 + "  " + update.PAKET, Path(tmp))
            self.assertTrue((Path(tmp) / "beatstudio").is_dir())
