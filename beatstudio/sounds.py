"""Selbst erzeugte Drum- und Bass-Sounds (keine fremden Samples)."""
import numpy as np

RATE = 44100


def _t(dauer):
    return np.arange(int(RATE * dauer)) / RATE


def _rauschen(n, seed):
    return np.random.default_rng(seed).uniform(-1, 1, n)


def kick():
    t = _t(0.35)
    freq = 45 + 110 * np.exp(-t * 28)
    return np.sin(2 * np.pi * np.cumsum(freq) / RATE) * np.exp(-t * 11)


def snare():
    t = _t(0.22)
    return (0.6 * _rauschen(t.size, 1) * np.exp(-t * 22)
            + 0.5 * np.sin(2 * np.pi * 185 * t) * np.exp(-t * 28))


def _hat(dauer, abfall, seed):
    t = _t(dauer)
    r = np.diff(_rauschen(t.size + 2, seed), n=2) / 4  # Hochpass
    return r * np.exp(-t * abfall)


def hihat():
    return _hat(0.07, 70, 2)


def openhat():
    return _hat(0.3, 12, 3)


def clap():
    t = _t(0.25)
    huell = sum(np.where(t >= s, np.exp(-(t - s) * 60), 0) for s in (0, 0.012, 0.024))
    return 0.45 * np.diff(_rauschen(t.size + 1, 4)) * huell


def bass():
    t = _t(0.4)
    return 0.8 * np.tanh(2 * np.sin(2 * np.pi * 55 * t)) * np.exp(-t * 6)


SPUREN = {"Kick": kick, "Snare": snare, "Clap": clap,
          "Hi-Hat": hihat, "Open Hat": openhat, "Bass": bass}
