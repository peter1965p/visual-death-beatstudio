"""Hörprobe: „Silent Night“ (Franz Gruber 1818, engl. Text John F. Young 1859, gemeinfrei).

    .venv/bin/python -m examples.stille_nacht
Ergebnis in exports/stille-nacht/: MP3 und BeatStudio-Projekt mit den Spuren Solo, Chor und Begleitung.
"""
from beatstudio.vortrag import erzeugen

BPM = 90
G4, A4, B4, C5, D5, E5, F5, E4, F4, D4 = 67, 69, 71, 72, 74, 76, 77, 64, 65, 62

STROPHE = [
    ("s'aI", [(G4, 1.5), (A4, .5)]), ("l@nt", [(G4, 1)]), ("n'aIt", [(E4, 3)]),
    ("h'oU", [(G4, 1.5), (A4, .5)]), ("li", [(G4, 1)]), ("n'aIt", [(E4, 3)]),
    ("'O:l", [(D5, 2)]), ("Iz", [(D5, 1)]), ("k'A:m", [(B4, 3)]),
    ("'O:l", [(C5, 2)]), ("Iz", [(C5, 1)]), ("br'aIt", [(G4, 3)]),
    ("r'aUnd", [(A4, 2)]), ("j'A:n", [(A4, 1)]), ("v'3:", [(C5, 1.5)]), ("dZIn", [(B4, .5), (A4, 1)]),
    ("m'V", [(G4, 1.5)]), ("D3", [(A4, .5)]), ("@nd", [(G4, 1)]), ("tS'aIld", [(E4, 3)]),
    ("h'oU", [(A4, 2)]), ("li", [(A4, 1)]), ("'In", [(C5, 1.5)]), ("f@nt", [(B4, .5)]), ("s'oU", [(A4, 1)]),
    ("t'En", [(G4, 1.5)]), ("d3", [(A4, .5)]), ("@nd", [(G4, 1)]), ("m'aIld", [(E4, 3)]),
    ("sl'i:p", [(D5, 2)]), ("In", [(D5, 1)]), ("h'E", [(F5, 1.5)]), ("v@n", [(D5, .5)]), ("li", [(B4, 1)]),
    ("p'i:s", [(C5, 3), (E5, 3)]),
    ("sl'i:p", [(C5, 1.5), (G4, .5)]), ("In", [(E4, 1)]), ("h'E", [(G4, 1.5)]), ("v@n", [(F4, .5)]),
    ("li", [(D4, 1)]), ("p'i:s", [(C5 - 12, 6)]),
]
AKKORDE = "C C C C G G C C F F C C F F C C G G C C C G C C".split()   # je Takt (3 Schläge)

def partitur():
    """Zwei Durchgänge: erst solo, dann mit Chor."""
    zeilen = []
    for chor in (False, True):
        zeilen.append({"silben": [[l, [list(n) for n in noten]] for l, noten in STROPHE], "pause": 0,
                       "akkorde": AKKORDE, "chor": chor})
    return {"titel": "Silent Night", "bpm": BPM, "takt": 3, "begleitung": "Ruhig", "zeilen": zeilen}


if __name__ == "__main__":
    print(erzeugen(partitur(), "Frau", "im Refrain", "en-us", "exports/stille-nacht"))
