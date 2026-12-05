"""Loop-Bibliothek: Loops sind Rezepte und werden bei jedem Tempo frisch erzeugt (kein Strecken nötig)."""
from dataclasses import dataclass
from functools import lru_cache

import numpy as np

from .sounds import RATE, SPUREN, _rauschen

KATEGORIEN = ("Drums", "Percussion", "Bass", "Melodie", "Pads", "Chor", "FX")

# Genre: (BPM, Grundton MIDI, Kick, Snare, Hat, Bass-Rhythmus)  x = Schlag, . = Pause
GENRES = {
    "House": (124, 33, "x...x...x...x...", "....x.......x...", "..x...x...x...x.", "..x...x...x...x."),
    "Techno": (132, 31, "x...x...x...x...", "............x...", "..x...x...x...xx", ".xx..xx..xx..xx."),
    "Trance": (138, 33, "x...x...x...x...", "....x.......x...", "..x...x...x...x.", ".xxx.xxx.xxx.xxx"),
    "Electro": (128, 28, "x...x...x.x.x...", "....x.......x...", "x.x.x.x.x.x.x.x.", "x..x..x.x..x..x."),
    "Synthwave": (100, 33, "x.......x.......", "....x.......x...", "x.x.x.x.x.x.x.x.", "xxxxxxxxxxxxxxxx"),
    "Hip-Hop": (92, 31, "x......x..x.....", "....x.......x...", "x.x.x.x.x.x.x.x.", "x......x..x....."),
    "Boom Bap": (88, 29, "x.x.......x..x..", "....x.......x...", "x.x.x.x.x.x.x.x.", "x.x.......x....."),
    "Trap": (140, 29, "x......x..x.....", "........x.......", "xxxxxxxxxxx.xxxx", "x......x..x....."),
    "Drum & Bass": (174, 29, "x.........x.....", "....x.......x...", "x.x.x.x.x.x.x.x.", "x.......x.x....."),
    "Dubstep": (140, 28, "x.........x.....", "........x.......", "x.x.x.x.x.x.x.x.", "x...x.x.x.......x"[:16]),
    "Pop": (112, 36, "x.......x.x.....", "....x.......x...", "x.x.x.x.x.x.x.x.", "x...x...x.x.x..."),
    "Rock": (120, 28, "x.......x.x.....", "....x.......x...", "x.x.x.x.x.x.x.x.", "x.x.x.x.x.x.x.x."),
    "Reggaeton": (96, 33, "x...x...x...x...", "...x..x....x..x.", "x.x.x.x.x.x.x.x.", "x..x..x.x..x..x."),
    "Lo-Fi": (78, 36, "x......x.x......", "....x.......x...", "x.x.x.x.x.x.x.x.", "x.......x.x....."),
    "Cinematic": (90, 26, "x.....x.x.......", "............x...", "....x.......x...", "x..............."),
}
MOLL = (0, 2, 3, 5, 7, 8, 10)
STUFEN = ((0, 5, 2, 6), (0, 3, 5, 4), (0, 6, 5, 6), (0, 2, 3, 4), (5, 6, 0, 0), (0, 0, 3, 4))
ANZAHL = {"Drums": 12, "Percussion": 6, "Bass": 8, "Melodie": 8, "Pads": 4, "Chor": 4, "FX": 3}
TAKTE = {"Drums": 2, "Percussion": 2, "Bass": 4, "Melodie": 4, "Pads": 4, "Chor": 4, "FX": 2}


@dataclass(frozen=True)
class Loop:
    id: str
    name: str
    genre: str
    kategorie: str
    nummer: int
    takte: int
    bpm: int


def bibliothek():
    return {l.id: l for l in (
        Loop(f"{g}/{k}/{n}", f"{g} {k} {n + 1:02d}", g, k, n, TAKTE[k], GENRES[g][0])
        for g in GENRES for k in KATEGORIEN for n in range(ANZAHL[k]))}


def _note(midi):
    return 440 * 2 ** ((midi - 69) / 12)


def _ton(art, midi, dauer):
    t = np.arange(int(RATE * dauer)) / RATE
    ph = t * _note(midi)
    saege = lambda p: 2 * (p % 1) - 1
    if art == 0:    # satter Sinus-Bass
        w = np.tanh(2.5 * np.sin(2 * np.pi * ph))
    elif art == 1:  # weiche Säge
        w = (saege(ph) + saege(ph * 1.006) + np.sin(np.pi * ph)) / 3
    elif art == 2:  # Rechteck
        w = 0.6 * np.sign(np.sin(2 * np.pi * ph))
    elif art == 3:  # Glocke/Pluck
        w = np.sin(2 * np.pi * ph + 2 * np.exp(-t * 9) * np.sin(4 * np.pi * ph))
    else:           # Fläche
        w = sum(saege(ph * d) for d in (0.994, 1.0, 1.007)) / 3
        w = np.convolve(w, np.ones(24) / 24, "same")
    rand = min(t.size // 4, int(RATE * (0.25 if art == 4 else 0.004)))
    h = np.ones(t.size)
    h[:rand] = np.linspace(0, 1, rand)
    h[-rand:] *= np.linspace(1, 0, rand)
    if art in (2, 3):
        h *= np.exp(-t * 5)
    return w * h


def _stimme(midi, n, vokal, rng):
    """Chorstimme: mehrere leicht verstimmte Sägezähne mit Vibrato durch Vokal-Formanten."""
    t = np.arange(n) / RATE
    roh = np.zeros(n)
    for _ in range(5):
        vib = 1 + 0.006 * np.sin(2 * np.pi * rng.uniform(4.5, 6) * t + rng.uniform(0, 6))
        ph = np.cumsum(_note(midi) * rng.uniform(0.993, 1.007) * vib) / RATE + rng.random()
        roh += 2 * (ph % 1) - 1
    f = np.fft.rfftfreq(n, 1 / RATE)
    formanten = {"A": ((800, 1), (1150, 0.6), (2900, 0.2)), "O": ((450, 1), (800, 0.5), (2830, 0.1))}[vokal]
    filt = sum(g * np.exp(-((f - mitte) / 130) ** 2) for mitte, g in formanten) + 0.03 * np.exp(-f / 1500)
    w = np.fft.irfft(np.fft.rfft(roh) * filt, n)
    rand = n // 8
    w[:rand] *= np.linspace(0, 1, rand)
    w[-rand:] *= np.linspace(1, 0, rand)
    return w / max(np.abs(w).max(), 1e-9)


@lru_cache(maxsize=1)
def _kit_basis():
    return {n: f() for n, f in SPUREN.items()}


def _kit(name, stimmung):
    k = _kit_basis()[name]
    return np.interp(np.arange(0, k.size, stimmung), np.arange(k.size), k)


@lru_cache(maxsize=256)
def erzeugen(loop, bpm):
    """Mono-Audio eines Loops im Projekttempo, exakt loop.takte lang."""
    rng = np.random.default_rng(sum(map(ord, loop.id)) * 1009 + loop.nummer)
    _, grund, kick, snare, hat, bassr = GENRES[loop.genre]
    schritt = RATE * 240 / bpm / 16
    n = round(schritt * 16 * loop.takte)
    mix = np.zeros(n)

    def setze(klang, s, laut):
        np.add.at(mix, (np.arange(klang.size) + round(s * schritt)) % n, klang * laut)

    k, nr = loop.kategorie, loop.nummer
    folge = STUFEN[(nr + list(GENRES).index(loop.genre)) % len(STUFEN)]

    def stufe(i, oktave=0):
        return grund + oktave * 12 + MOLL[i % 7] + 12 * (i // 7)

    if k == "Drums":
        stimmung = (1.0, 0.85, 1.18, 0.93)[nr % 4]
        for takt in range(loop.takte):
            for name, muster, laut in (("Kick", kick, 0.8), ("Clap" if nr % 3 == 2 else "Snare", snare, 0.55),
                                       ("Hi-Hat", hat, 0.35)):
                for i, c in enumerate(muster):
                    an = c == "x"
                    if nr and i % 4 and rng.random() < (0.12 if name == "Hi-Hat" else 0.045):
                        an = not an
                    if an:
                        setze(_kit(name, stimmung), takt * 16 + i, laut * rng.uniform(0.85, 1))
            if nr % 2:
                setze(_kit("Open Hat", stimmung), takt * 16 + 14, 0.25)
        if nr >= 8:  # Fill am Ende
            for i in range(n // round(schritt) - 4, round(16 * loop.takte)):
                setze(_kit("Snare", stimmung * (1 + (i % 4) * 0.1)), i, 0.35)
    elif k == "Percussion":
        klang = ("Hi-Hat", "Open Hat", "Clap")[nr % 3]
        stimmung = (1.0, 1.5, 0.7)[nr // 3 % 3] if nr >= 3 else 1.0
        muster = rng.random(16) < (0.7, 0.3, 0.2)[nr % 3]
        muster[(2, 4, 12)[nr % 3]] = True
        for i in range(16 * loop.takte):
            if muster[i % 16]:
                setze(_kit(klang, stimmung), i, 0.4 * (1 if i % 4 == 0 else rng.uniform(0.4, 0.8)))
    elif k == "Bass":
        rhythmus = list(bassr)
        for _ in range(nr):
            i = rng.integers(1, 16)
            rhythmus[i] = "x" if rhythmus[i] == "." else "."
        spruenge = rng.choice((0, 0, 0, 7, 12), 16)
        for takt in range(loop.takte):
            for i, c in enumerate(rhythmus):
                if c == "x":
                    laenge = 1
                    while i + laenge < 16 and rhythmus[i + laenge] == "." and laenge < 4:
                        laenge += 1
                    setze(_ton(nr % 3, stufe(folge[takt % 4]) + spruenge[i], laenge * schritt / RATE),
                          takt * 16 + i, 0.4)
    elif k == "Melodie":
        raster = 1 if nr % 4 == 0 else 2
        motiv = [None if rng.random() < 0.25 and i else int(rng.choice((0, 2, 4, 6, 7)))
                 for i in range(0, 16, raster)]
        for takt in range(loop.takte):
            for j, ton in enumerate(motiv):
                if ton is not None:
                    setze(_ton((3, 2, 1, 3)[nr % 4], stufe(folge[takt % 4] + ton, 2), raster * schritt * 1.5 / RATE),
                          takt * 16 + j * raster, 0.3)
    elif k == "Pads":
        for takt in range(loop.takte):
            for ton in (0, 2, 4, 6)[:3 + nr % 2]:
                setze(_ton(4 if nr < 2 else 1, stufe(folge[takt % 4] + ton, 1 + nr // 2 % 2), 16 * schritt / RATE),
                      takt * 16, 0.22)
    elif k == "Chor":
        laenge = round(16 * schritt)
        for takt in range(loop.takte):
            for ton in (0, 2, 4, 7)[:3 + nr // 2]:
                setze(_stimme(stufe(folge[takt % 4] + ton, 2), laenge, "AO"[nr % 2], rng), takt * 16, 0.2)
    else:  # FX
        t = np.arange(n) / n
        r = np.convolve(_rauschen(n, 10 + nr), np.ones(6) / 6, "same")
        if nr == 0:    # Riser
            mix = 0.5 * r * t ** 2 + 0.25 * t ** 2 * np.sin(2 * np.pi * np.cumsum(200 + 1600 * t ** 2) / RATE)
        elif nr == 1:  # Impact
            zeit = t * n / RATE
            mix = 0.8 * np.sin(2 * np.pi * 42 * zeit) * np.exp(-zeit * 2) + 0.4 * r * np.exp(-zeit * 5)
        else:          # Downlifter
            mix = 0.45 * r * (1 - t) ** 2
    spitze = np.abs(mix).max()
    if spitze > 0.9:
        mix *= 0.9 / spitze
    mix.setflags(write=False)
    return mix
