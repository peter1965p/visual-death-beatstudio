# Visual Death BeatStudio

Beats bauen unter Linux: Step-Sequencer, Loop-Spuren, BPM, Mixer, Export als MP3 und Video.
Die KI (Standard: Claude-Code-Abo, auch API und Ollama) liefert Patterns und Arrangement als JSON, das Programm rendert das Audio.
Sounds: selbst erzeugt oder CC0.

Stand 0.1.0: Step-Sequencer (6 Spuren, 16 Schritte), BPM, Mixer, Speichern/Laden, Export MP3/WAV. KI und Video folgen.

Start: `.venv/bin/python -m beatstudio` · Tests: `.venv/bin/python -m unittest discover tests`

## Einrichten
    python -m venv --system-site-packages .venv
    .venv/bin/pip install -r requirements.txt

Benötigt außerdem ffmpeg.
