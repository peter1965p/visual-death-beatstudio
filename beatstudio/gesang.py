"""Gesang aus Silben und Noten.

espeak-ng spricht jede Silbe, der WORLD-Vocoder (pyworld) legt sie auf die Melodie:
Konsonanten bleiben kurz, der Vokal wird auf die Notenlänge gehalten.
"""
import subprocess
import tempfile
import warnings
import wave
from functools import lru_cache
from pathlib import Path

import numpy as np

with warnings.catch_warnings():
    warnings.simplefilter("ignore")  # pyworld nutzt noch pkg_resources
    import pyworld as pw

from .sounds import RATE

PERIODE = 0.005  # Sekunden je Analyse-Fenster


@lru_cache(maxsize=512)
def silbe(laute, stimme):
    """Analysiert eine gesprochene Silbe (Laute in espeak-Schreibweise)."""
    with tempfile.TemporaryDirectory() as d:
        ziel = str(Path(d, "s.wav"))
        subprocess.run(["espeak-ng", "-v", stimme, "-s", "110", "-w", ziel, "--", f"[[{laute}]]"],
                       check=True, capture_output=True)
        with wave.open(ziel) as w:
            fs = w.getframerate()
            x = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(float) / 32768
    laut = np.nonzero(np.abs(x) > 0.01)[0]
    if not laut.size:
        raise ValueError(f"Silbe „{laute}“ ergibt keinen Ton")
    x = np.ascontiguousarray(x[max(0, laut[0] - 100):laut[-1] + 100])
    f0, t = pw.harvest(x, fs, frame_period=PERIODE * 1000)
    sp = pw.cheaptrick(x, f0, t, fs)
    ap = pw.d4c(x, f0, t, fs, threshold=0.0)  # sonst wird ein langes „i“ zu Rauschen
    # Vokalkern: längster stimmhafter Abschnitt mit viel Energie. Gehalten wird an seiner
    # lautesten Stelle (im vorderen Teil, damit Zwielaute wie „ai“ auf dem „a“ liegen).
    k = sp.shape[1]
    band = sp[:, int(200 / (fs / 2) * k):int(3500 / (fs / 2) * k)].sum(axis=1)
    kern = (f0 > 0) & (band > 0.08 * band.max())
    if not kern.any():
        kern = band > 0.3 * band.max()
    kanten = np.flatnonzero(np.diff(np.r_[0, kern.astype(int), 0]))
    a, b = max(zip(kanten[::2], kanten[1::2]), key=lambda p: p[1] - p[0])
    glatt = np.convolve(band, np.ones(5) / 5, "same")
    halt = a + int(np.argmax(glatt[a:a + max(1, int((b - a) * 0.75))]))
    return fs, f0, sp, ap, int(a), int(b), int(halt)


def _abbildung(n, a, b, halt, laenge):
    """Welches Quellfenster erklingt wann? Anlaut, Vokal-Anfang, Halten, Vokal-Ende, Auslaut."""
    anfang = np.arange(0, halt)
    ende = np.arange(halt, n)
    rest = a + laenge - anfang.size - ende.size
    if rest > 0:  # leicht um den Haltepunkt pendeln, sonst klingt es starr
        weite = min(4.0, (b - a) * 0.15)
        mitte = halt + weite * np.sin(np.arange(rest) * PERIODE * 2 * np.pi * 1.7)
        return np.r_[anfang, mitte, ende]
    return np.r_[np.arange(a), np.linspace(a, n - 1, max(2, laenge))]


def _vokal_anpassen(sp, hz, vokal, fs):
    """Wie beim echten Singen: Liegt der Ton über dem ersten Formanten, wandert der Formant mit.

    Sonst bliebe etwa bei einem hohen „i“ vom Grundton fast nichts übrig.
    """
    achse = np.linspace(0, fs / 2, sp.shape[1])
    tief = (achse >= 150) & (achse <= 1000)
    f1 = achse[tief][np.argmax(vokal[tief])]
    for i in np.flatnonzero(hz * 1.05 > f1):
        neu, fest = hz[i] * 1.05, max(1900.0, hz[i] * 2.6)
        sp[i] = np.interp(np.interp(achse, (0, neu, fest, fs / 2), (0, f1, fest, fs / 2)), achse, sp[i])


def singen(silben, bpm, stimme="en-us+f3", verstimmung=0.0, vibrato=0.3, seed=0):
    """silben: [(laute, [(midi, schläge), ...]), ...]; laute "" = Pause. Ergibt Mono-Audio."""
    rng = np.random.default_rng(seed)
    schlag = 60 / bpm
    gesamt = sum(d for _, noten in silben for _, d in noten) * schlag
    aus = np.zeros(int((gesamt + 1) * RATE))
    daten = [silbe(laute, stimme) if laute else None for laute, _ in silben]
    zeit, vorher = 0.0, None
    for i, ((laute, noten), d) in enumerate(zip(silben, daten)):
        dauer = sum(x for _, x in noten) * schlag
        if d is None:
            zeit, vorher = zeit + dauer, None
            continue
        fs, f0, sp, ap, a, b, halt = d
        # Der Anlaut kommt vor dem Schlag; Platz für den Anlaut der nächsten Silbe lassen
        danach = daten[i + 1][4] * PERIODE if i + 1 < len(daten) and daten[i + 1] else 0
        laenge = max(8, int((dauer - min(danach, dauer * 0.4)) / PERIODE))
        wo = np.clip(_abbildung(f0.size, a, b, halt, laenge), 0, f0.size - 1)
        unten = wo.astype(int)
        oben = np.minimum(unten + 1, f0.size - 1)
        anteil = (wo - unten)[:, None]
        sp2 = np.ascontiguousarray(np.exp((1 - anteil) * np.log(sp[unten]) + anteil * np.log(sp[oben])))
        ap2 = np.ascontiguousarray((1 - anteil) * ap[unten] + anteil * ap[oben])
        t = (np.arange(wo.size) - a) * PERIODE          # 0 = Schlag
        hoehe = np.full(wo.size, float(noten[0][0]))
        seit = np.maximum(t, 0)
        ab = 0.0
        for midi, x in noten:                            # Bindebogen: mehrere Töne auf einer Silbe
            hoehe[t >= ab] = midi
            seit[t >= ab] = t[t >= ab] - ab
            ab += x * schlag
        start = vorher if vorher is not None else noten[0][0] - 0.8
        hoehe = np.r_[np.full(8, start), hoehe]          # weich von Ton zu Ton gleiten
        hoehe = np.convolve(np.pad(hoehe, (0, 8), "edge"), np.ones(13) / 13, "same")[8:-8]
        tiefe = vibrato * np.clip((seit - 0.25) / 0.35, 0, 1)
        hoehe += tiefe * np.sin(2 * np.pi * 5.4 * (t + zeit) + seed)
        hoehe += np.convolve(rng.normal(0, 0.12, wo.size + 24), np.ones(25) / 25, "valid")
        hz = 440 * 2 ** ((hoehe + verstimmung - 69) / 12)
        _vokal_anpassen(sp2, np.where((wo >= a) & (wo < b), hz, 0.0), sp[halt], fs)
        stimmhaft = (f0[np.round(wo).astype(int)] > 0) | ((wo >= a) & (wo < b))
        y = pw.synthesize(np.ascontiguousarray(np.where(stimmhaft, hz, 0.0)), sp2, ap2, fs, PERIODE * 1000)
        # auf die Ausgaberate bringen und gleich laut machen
        m = int(round(y.size * RATE / fs))
        y = np.fft.irfft(np.fft.rfft(y), m) * (m / y.size)
        kern = y[int(a * PERIODE * RATE):int((a + laenge * 0.8) * PERIODE * RATE)]
        y *= 0.16 / max(np.sqrt(np.mean(kern ** 2)) if kern.size else 0, 1e-4)
        rein, raus = min(m // 4, 300), min(m // 3, 1800)
        y[:rein] *= np.linspace(0, 1, rein)
        y[-raus:] *= np.linspace(1, 0, raus)
        von = int((zeit - a * PERIODE) * RATE)
        if von < 0:
            y, von = y[-von:], 0
        stueck = y[:aus.size - von]
        aus[von:von + stueck.size] += stueck
        zeit, vorher = zeit + dauer, noten[-1][0]
    return np.clip(aus[:int((gesamt + 0.5) * RATE)], -0.98, 0.98)
