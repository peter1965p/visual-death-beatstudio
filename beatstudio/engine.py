"""Pattern-Modell, Rendern und Export."""
import json
import subprocess
import wave
from dataclasses import asdict, dataclass, field

import numpy as np

from .sounds import RATE, SPUREN

SCHRITTE = 16


@dataclass
class Spur:
    schritte: list = field(default_factory=lambda: [False] * SCHRITTE)
    lautstaerke: float = 0.8
    stumm: bool = False


@dataclass
class Pattern:
    bpm: int = 120
    spuren: dict = field(default_factory=lambda: {n: Spur() for n in SPUREN})

    def speichern(self, pfad):
        with open(pfad, "w", encoding="utf-8") as f:
            json.dump(asdict(self), f, indent=1)

    @classmethod
    def laden(cls, pfad):
        with open(pfad, encoding="utf-8") as f:
            return cls.aus_dict(json.load(f))

    @classmethod
    def aus_dict(cls, d):
        p = cls(bpm=min(220, max(60, int(d["bpm"]))))
        for name, s in d["spuren"].items():
            if name in p.spuren:
                schritte = [bool(x) for x in s["schritte"]][:SCHRITTE]
                schritte += [False] * (SCHRITTE - len(schritte))
                p.spuren[name] = Spur(schritte, float(s.get("lautstaerke", 0.8)),
                                      bool(s.get("stumm", False)))
        return p


def schritt_samples(bpm):
    return round(RATE * 60 / bpm / 4)  # Sechzehntel


def render(pattern, takte=1):
    """Mono-Float-Audio. Ausklänge laufen vorne wieder rein, damit der Loop nahtlos ist."""
    schritt = schritt_samples(pattern.bpm)
    mix = np.zeros(schritt * SCHRITTE)
    for name, spur in pattern.spuren.items():
        if spur.stumm:
            continue
        klang = SPUREN[name]() * spur.lautstaerke * 0.6
        for i, an in enumerate(spur.schritte):
            if an:
                np.add.at(mix, (np.arange(klang.size) + i * schritt) % mix.size, klang)
    spitze = np.abs(mix).max()
    if spitze > 1:
        mix /= spitze
    return np.tile(mix, takte)


def pcm16(audio):
    return (np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes()


def wav_schreiben(pfad, audio):
    with wave.open(str(pfad), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm16(audio))


def mp3_schreiben(pfad, audio):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "s16le", "-ar", str(RATE),
                    "-ac", "1", "-i", "pipe:0", "-b:a", "192k", str(pfad)],
                   input=pcm16(audio), check=True)
