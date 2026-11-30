"""Oberfläche: Step-Sequencer mit Mixer."""
import sys

from PyQt6.QtCore import QBuffer, QByteArray, QIODevice, Qt, QTimer
from PyQt6.QtMultimedia import QAudio, QAudioFormat, QAudioSink, QMediaDevices
from PyQt6.QtWidgets import (QApplication, QCheckBox, QFileDialog, QGridLayout, QHBoxLayout,
                             QLabel, QMainWindow, QMessageBox, QPushButton, QSlider, QSpinBox,
                             QVBoxLayout, QWidget)

from . import engine
from .sounds import RATE, SPUREN

STIL = """
QWidget { background: #0f1724; color: #e6ecf5; font-size: 13px; }
QPushButton { background: #1d4ed8; border: 0; border-radius: 6px; padding: 7px 14px; }
QPushButton:hover { background: #2563eb; }
QPushButton#schritt { background: #1e293b; min-width: 30px; min-height: 30px; padding: 0; }
QPushButton#schritt[viertel="true"] { background: #2c3b55; }
QPushButton#schritt:checked { background: #f97316; }
QPushButton#schritt[jetzt="true"] { border: 2px solid #60a5fa; }
QSpinBox { background: #1e293b; padding: 4px; }
"""


class Fenster(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Visual Death BeatStudio")
        self.pattern = engine.Pattern()
        self.knoepfe, self.regler = {}, {}
        self.sink = None
        self.daten = b""
        self.pos = 0

        wurzel = QWidget()
        layout = QVBoxLayout(wurzel)
        leiste = QHBoxLayout()
        self.play = QPushButton("▶ Abspielen")
        self.play.clicked.connect(self.umschalten)
        leiste.addWidget(self.play)
        leiste.addWidget(QLabel("BPM"))
        self.bpm = QSpinBox()
        self.bpm.setRange(60, 220)
        self.bpm.setValue(self.pattern.bpm)
        self.bpm.valueChanged.connect(self.bpm_neu)
        leiste.addWidget(self.bpm)
        leiste.addStretch()
        for text, aktion in (("Leeren", self.leeren), ("Öffnen", self.oeffnen),
                             ("Speichern", self.speichern), ("Export MP3/WAV", self.export)):
            b = QPushButton(text)
            b.clicked.connect(aktion)
            leiste.addWidget(b)
        layout.addLayout(leiste)

        gitter = QGridLayout()
        for z, name in enumerate(SPUREN):
            gitter.addWidget(QLabel(name), z, 0)
            reihe = []
            for i in range(engine.SCHRITTE):
                b = QPushButton()
                b.setObjectName("schritt")
                b.setCheckable(True)
                b.setProperty("viertel", i % 4 == 0)
                b.toggled.connect(lambda an, n=name, i=i: self.setzen(n, i, an))
                gitter.addWidget(b, z, i + 1)
                reihe.append(b)
            self.knoepfe[name] = reihe
            laut = QSlider(Qt.Orientation.Horizontal)
            laut.setRange(0, 100)
            laut.setFixedWidth(100)
            laut.valueChanged.connect(lambda v, n=name: self.mischen(n, "lautstaerke", v / 100))
            stumm = QCheckBox("Stumm")
            stumm.toggled.connect(lambda v, n=name: self.mischen(n, "stumm", v))
            gitter.addWidget(laut, z, engine.SCHRITTE + 1)
            gitter.addWidget(stumm, z, engine.SCHRITTE + 2)
            self.regler[name] = (laut, stumm)
        layout.addLayout(gitter)
        self.setCentralWidget(wurzel)

        self.takt = QTimer(self)
        self.takt.timeout.connect(self.fuettern)
        self.anzeigen(self.start_pattern())

    @staticmethod
    def start_pattern():
        p = engine.Pattern()
        for name, schritte in {"Kick": (0, 4, 8, 12), "Snare": (4, 12),
                               "Hi-Hat": range(2, 16, 4), "Bass": (0, 7, 10)}.items():
            for i in schritte:
                p.spuren[name].schritte[i] = True
        return p

    def anzeigen(self, pattern):
        self.pattern = pattern
        self.bpm.setValue(pattern.bpm)
        for name, spur in pattern.spuren.items():
            for i, b in enumerate(self.knoepfe[name]):
                b.setChecked(spur.schritte[i])
            laut, stumm = self.regler[name]
            laut.setValue(round(spur.lautstaerke * 100))
            stumm.setChecked(spur.stumm)
        self.neu_rendern()

    def setzen(self, name, i, an):
        self.pattern.spuren[name].schritte[i] = an
        self.neu_rendern()

    def mischen(self, name, feld, wert):
        setattr(self.pattern.spuren[name], feld, wert)
        self.neu_rendern()

    def bpm_neu(self, wert):
        self.pattern.bpm = wert
        self.neu_rendern()

    def leeren(self):
        self.anzeigen(engine.Pattern(bpm=self.pattern.bpm))

    def neu_rendern(self):
        alt = len(self.daten)
        self.daten = engine.pcm16(engine.render(self.pattern))
        if alt:  # Position im Takt beibehalten
            self.pos = (self.pos * len(self.daten) // alt) & ~1

    # --- Wiedergabe: Loop wird häppchenweise nachgeschoben, Änderungen wirken sofort ---
    def umschalten(self):
        if self.sink:
            self.stoppen()
            return
        fmt = QAudioFormat()
        fmt.setSampleRate(RATE)
        fmt.setChannelCount(1)
        fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
        self.sink = QAudioSink(QMediaDevices.defaultAudioOutput(), fmt)
        self.sink.setBufferSize(RATE // 5)  # ca. 0,1 s
        self.ausgabe = self.sink.start()
        if self.sink.error() != QAudio.Error.NoError:
            self.sink = None
            QMessageBox.warning(self, "Audio", "Kein Audioausgang verfügbar.")
            return
        self.pos = 0
        self.play.setText("■ Stopp")
        self.takt.start(10)

    def stoppen(self):
        self.takt.stop()
        self.sink.stop()
        self.sink = None
        self.play.setText("▶ Abspielen")
        self.markieren(None)

    def fuettern(self):
        frei = self.sink.bytesFree() & ~1
        while frei > 0:
            stueck = self.daten[self.pos:self.pos + frei]
            n = self.ausgabe.write(stueck)
            if n <= 0:
                break
            self.pos = (self.pos + n) % len(self.daten)
            frei -= n
        puffer = self.sink.bufferSize() - self.sink.bytesFree()
        hoerbar = (self.pos - puffer) % len(self.daten)
        self.markieren(hoerbar * engine.SCHRITTE // len(self.daten))

    def markieren(self, schritt):
        if schritt == getattr(self, "markiert", None):
            return
        alt, self.markiert = getattr(self, "markiert", None), schritt
        for i in (alt, schritt):
            if i is None:
                continue
            for reihe in self.knoepfe.values():
                b = reihe[i]
                b.setProperty("jetzt", i == schritt)
                b.style().unpolish(b)
                b.style().polish(b)

    def speichern(self):
        pfad, _ = QFileDialog.getSaveFileName(self, "Speichern", "beat.json", "Beat (*.json)")
        if pfad:
            self.versuchen(lambda: self.pattern.speichern(pfad))

    def oeffnen(self):
        pfad, _ = QFileDialog.getOpenFileName(self, "Öffnen", "", "Beat (*.json)")
        if pfad:
            self.versuchen(lambda: self.anzeigen(engine.Pattern.laden(pfad)))

    def export(self):
        pfad, _ = QFileDialog.getSaveFileName(self, "Export", "beat.mp3", "Audio (*.mp3 *.wav)")
        if not pfad:
            return
        schreiben = engine.wav_schreiben if pfad.lower().endswith(".wav") else engine.mp3_schreiben
        self.versuchen(lambda: schreiben(pfad, engine.render(self.pattern, takte=8)))

    def versuchen(self, aktion):
        try:
            aktion()
        except Exception as e:  # Fehler anzeigen statt abstürzen
            QMessageBox.warning(self, "Fehler", str(e))


def main():
    app = QApplication(sys.argv)
    app.setStyleSheet(STIL)
    f = Fenster()
    f.show()
    sys.exit(app.exec())
