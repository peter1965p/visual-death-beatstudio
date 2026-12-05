"""Song: 10 Spuren mit Clips, Mischpult, Effekte, Rendern, Speichern."""
import json
import subprocess
import wave
from dataclasses import asdict, dataclass, field
from functools import lru_cache
from pathlib import Path

import numpy as np

from . import engine, loops
from .sounds import RATE

KANAELE = 10
BIB = loops.bibliothek()
NAMEN = ("Drums", "Percussion", "Bass", "Melodie", "Pads", "Chor", "FX", "Spur 8", "Spur 9", "Spur 10")


@dataclass
class Kanal:
    name: str
    laut: float = 0.8
    pan: float = 0.0
    echo: float = 0.0
    hall: float = 0.0
    mute: bool = False
    solo: bool = False


@dataclass
class Clip:
    spur: int
    start: int      # Takt, ab 0
    takte: int
    quelle: str     # Loop-ID, "datei:<Pfad>" oder "pattern:<Nr>"


@dataclass
class Song:
    bpm: int = 124
    master: float = 0.9
    kanaele: list = field(default_factory=lambda: [Kanal(n) for n in NAMEN])
    clips: list = field(default_factory=list)
    patterns: list = field(default_factory=list)   # Dicts aus dem Step-Sequencer

    def takte(self):
        return max((c.start + c.takte for c in self.clips), default=0)

    def clip_bei(self, spur, takt):
        return next((c for c in self.clips if c.spur == spur and c.start <= takt < c.start + c.takte), None)

    def setzen(self, clip):
        """Legt einen Clip ab; überlappte Clips derselben Spur weichen."""
        self.clips = [c for c in self.clips if c.spur != clip.spur
                      or c.start + c.takte <= clip.start or c.start >= clip.start + clip.takte]
        self.clips.append(clip)

    def name(self, quelle):
        if quelle.startswith("datei:"):
            return Path(quelle[6:]).stem
        if quelle.startswith("pattern:"):
            return f"Pattern {int(quelle[8:]) + 1}"
        return BIB[quelle].name

    def laenge(self, quelle):
        if quelle.startswith("datei:"):
            takte = datei(quelle[6:]).size / (RATE * 240 / self.bpm)
            return max(1, round(takte))
        return 1 if quelle.startswith("pattern:") else BIB[quelle].takte

    def audio(self, quelle):
        if quelle.startswith("datei:"):
            return datei(quelle[6:])
        if quelle.startswith("pattern:"):
            p = engine.Pattern.aus_dict(self.patterns[int(quelle[8:])])
            p.bpm = self.bpm
            return engine.render(p)
        return loops.erzeugen(BIB[quelle], self.bpm)

    def speichern(self, pfad):
        Path(pfad).write_text(json.dumps(asdict(self), indent=1), encoding="utf-8")

    @classmethod
    def laden(cls, pfad):
        d = json.loads(Path(pfad).read_text(encoding="utf-8"))
        s = cls(int(d["bpm"]), float(d["master"]), [Kanal(**k) for k in d["kanaele"]][:KANAELE],
                [Clip(**c) for c in d["clips"]], d["patterns"])
        for c in s.clips:  # früh scheitern statt beim Abspielen
            s.audio(c.quelle)
        return s


@lru_cache(maxsize=64)
def datei(pfad):
    """Eigene Audiodatei über ffmpeg als Mono laden (höchstens 10 Minuten)."""
    roh = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", "file:" + pfad, "-t", "600",
                          "-f", "f32le", "-ac", "1", "-ar", str(RATE), "pipe:1"],
                         capture_output=True, check=True).stdout
    a = np.frombuffer(roh, "<f4").astype(float)
    if not a.size:
        raise ValueError("Datei enthält kein Audio")
    return a


def _echo(a, anteil, bpm):
    d = round(RATE * 60 / bpm * 0.75)  # punktierte Achtel
    aus = a.copy()
    for i in range(1, 6):
        if i * d >= a.size:
            break
        aus[i * d:] += a[:-i * d] * anteil * 0.6 ** (i - 1)
    return aus


@lru_cache(maxsize=2)
def _raum(seite):
    t = np.arange(int(RATE * 1.6)) / RATE
    ir = np.random.default_rng(20 + seite).standard_normal(t.size) * np.exp(-t * 4)
    return ir / np.sqrt(np.sum(ir ** 2))


def _hall(a, anteil, seite):
    """Faltung blockweise: schnell und sparsam, auch bei langen Songs."""
    ir = _raum(seite)
    block = 1 << 17
    schritt = block - ir.size + 1
    filt = np.fft.rfft(ir, block)
    nass = np.zeros(a.size, np.float32)
    for von in range(0, a.size, schritt):
        stueck = np.fft.irfft(np.fft.rfft(a[von:von + schritt], block) * filt, block)
        bis = min(a.size, von + block)
        nass[von:bis] += stueck[:bis - von]
    return a + nass * (anteil * 0.5)


def render(song):
    """Stereo (n, 2). Länge = letzter Clip."""
    takt = RATE * 240 / song.bpm
    n = round(takt * song.takte())
    mix = np.zeros((n, 2), np.float32)
    solo = any(k.solo for k in song.kanaele)
    for i, kanal in enumerate(song.kanaele):
        clips = [c for c in song.clips if c.spur == i]
        if not clips or kanal.mute or (solo and not kanal.solo):
            continue
        spur = np.zeros(n, np.float32)
        for c in clips:
            a = song.audio(c.quelle)
            von, bis = round(c.start * takt), round((c.start + c.takte) * takt)
            stueck = np.resize(a, bis - von).copy()  # kürzere Loops wiederholen
            if c.quelle.startswith("datei:") and a.size < bis - von:
                stueck[a.size:] = 0
            blende = min(64, stueck.size)
            stueck[-blende:] *= np.linspace(1, 0, blende)
            spur[von:bis] += stueck[:n - von]
        if kanal.echo:
            spur = _echo(spur, kanal.echo, song.bpm)
        winkel = (kanal.pan + 1) * np.pi / 4
        for s, g in enumerate((np.cos(winkel), np.sin(winkel))):
            seite = _hall(spur, kanal.hall, s) if kanal.hall else spur
            mix[:, s] += seite * kanal.laut * g * 1.2
    mix *= song.master
    spitze = np.abs(mix).max() if n else 0
    return mix / spitze * 0.98 if spitze > 0.98 else mix


def exportieren(pfad, audio):
    daten = engine.pcm16(audio)
    if str(pfad).lower().endswith(".wav"):
        with wave.open(str(pfad), "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(RATE)
            w.writeframes(daten)
    else:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "s16le", "-ar", str(RATE), "-ac", "2",
                        "-i", "pipe:0", "-b:a", "192k", "file:" + str(pfad)], input=daten, check=True)
