# Visual Death BeatStudio

![Playlist und Mischpult](docs/screenshot.png)

Beats bauen unter Linux: Step-Sequencer, Loop-Spuren, BPM, Mixer, Export als MP3 und Video.
Die KI (Standard: Claude-Code-Abo, auch API und Ollama) liefert Patterns und Arrangement als JSON, das Programm rendert das Audio.
Sounds: selbst erzeugt oder CC0.

Status: **Beta**. Stand 0.3.0: Playlist mit 10 Spuren, 675 erzeugte Loops (inkl. Synth-Chor), KI-Composer über das Claude-Abo in 15 Genres, Drag & Drop (auch eigene Dateien), Mischpult mit Pan, Echo, Hall, Mute, Solo und Master, Pattern-Editor, Export MP3/WAV. Weitere Effekte, API/Ollama und Video folgen.

Bedienung: Clips ziehen (Strg = kopieren), rechte Kante = Länge, Rechtsklick = löschen, Klick ins Lineal = springen, Leertaste = Play/Pause.

Start: `.venv/bin/python -m beatstudio` · Tests: `.venv/bin/python -m unittest discover tests`

## Einrichten
    python -m venv --system-site-packages .venv
    .venv/bin/pip install -r requirements.txt

Benötigt außerdem ffmpeg.

## Updates
Sucht beim Start und per Knopf „⟳“ nach neuen Releases, eingespielt wird erst nach deiner Zustimmung.

## Gesang (experimentell)
`beatstudio/gesang.py` singt Silben auf Noten (espeak-ng + WORLD-Vocoder, alles lokal; klingt synthetisch).
Hörprobe: `.venv/bin/python -m examples.stille_nacht`, dann `exports/stille-nacht/song.vdbs` in BeatStudio öffnen.
Eigener Text: Knopf „🎤 Text singen“. Claude (Abo) komponiert Noten und Akkorde, gesungen wird lokal.
Ergebnis (Projekt, MP3, Einzelspuren) liegt in `~/Musik/BeatStudio/`. Benötigt espeak-ng.

## Lizenz

MIT, siehe `LICENSE`. Eingebundene Bibliotheken (u. a. PyQt6, GPL) stehen unter ihren eigenen Lizenzen.
