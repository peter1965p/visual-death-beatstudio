"""Hauptfenster im DAW-Stil: Transport, Loop-Browser, Playlist, Mischpult."""
import copy
import json
import re
import shutil
import os
import sys
import tempfile
import threading
import time
from dataclasses import asdict
from pathlib import Path

import numpy as np
from PyQt6.QtCore import QMimeData, QProcess, QProcessEnvironment, QStandardPaths, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QAction, QColor, QDrag, QKeySequence, QPainter, QPen, QPolygonF, QShortcut
from PyQt6.QtMultimedia import QAudio, QAudioFormat, QAudioSink, QMediaDevices
from PyQt6.QtCore import QPointF, QRect, QRectF
from PyQt6.QtWidgets import (QApplication, QComboBox, QDial, QDialog, QPlainTextEdit, QFileDialog, QFrame, QGridLayout, QHBoxLayout,
                             QLabel, QLineEdit, QMainWindow, QMessageBox, QProgressBar, QPushButton,
                             QScrollArea, QSlider, QSpinBox, QSplitter, QTreeWidget, QTreeWidgetItem,
                             QVBoxLayout, QWidget)

from . import __version__, engine, ki, loops, song as songmod, update_ui, vortrag
from .sequencer import Fenster as Sequencer
from .song import BIB, Clip, Song
from .sounds import RATE

MIME = "application/x-beatstudio-quelle"
ENDUNGEN = (".wav", ".mp3", ".ogg", ".flac", ".aiff", ".m4a")
FARBEN = ["#f97316", "#fb923c", "#3b82f6", "#60a5fa", "#6366f1", "#e11d48", "#d97706", "#0ea5e9", "#818cf8", "#f59e0b"]
KOPF, ZEILE, LINEAL = 110, 44, 24

STIL = """
QWidget { background: #2b3138; color: #d5dde6; font-size: 12px; }
QFrame#leiste { background: #3a424b; border-bottom: 1px solid #15181c; }
QFrame#kanal { background: #333a42; border: 1px solid #1c2025; border-radius: 3px; }
QFrame#kanal QWidget { background: #333a42; }
QPushButton { background: #48515c; border: 1px solid #1c2025; border-radius: 3px; padding: 5px 10px; }
QPushButton:hover { background: #56616e; }
QPushButton:checked { background: #f97316; color: #15181c; }
QLabel#zeit { background: #15181c; color: #fb923c; font: bold 22px monospace; padding: 3px 14px; border-radius: 3px; }
QSpinBox, QLineEdit, QComboBox, QPlainTextEdit { background: #1e2328; border: 1px solid #15181c; padding: 4px; }
QTreeWidget { background: #23282e; border: 0; }
QTreeWidget::item:selected { background: #1d4ed8; }
QProgressBar { background: #15181c; border: 0; }
QProgressBar::chunk { background: #f97316; }
QSlider::groove:vertical { background: #15181c; width: 4px; }
QSlider::handle:vertical { background: #c3ccd6; height: 12px; margin: 0 -8px; border-radius: 2px; }
"""


def wellenform(a):
    a = np.abs(a)
    stufen = np.array([t.max() if t.size else 0 for t in np.array_split(a, 400)])
    return stufen / max(stufen.max(), 1e-9)


def berechnen(stand):
    """Läuft im Hintergrund: Song mischen und Wellenformen der Clips erzeugen."""
    wellen = {(q, stand.bpm): wellenform(stand.audio(q)) for q in {c.quelle for c in stand.clips}}
    audio = songmod.render(stand)
    return audio, engine.pcm16(audio), wellen


class Browser(QTreeWidget):
    vorhoeren = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.setHeaderHidden(True)
        self.setDragEnabled(True)
        self.ordner = []
        self.itemDoubleClicked.connect(lambda i, _: i.data(0, Qt.ItemDataRole.UserRole) and
                                       self.vorhoeren.emit(i.data(0, Qt.ItemDataRole.UserRole)))

    def fuellen(self, suche="", genre="Alle Genres"):
        self.clear()
        suche = suche.lower()
        knoten = {}

        def eintrag(eltern, text, quelle=None):
            i = QTreeWidgetItem(eltern, [text])
            i.setData(0, Qt.ItemDataRole.UserRole, quelle)
            return i

        for pfad in self.ordner:
            if suche in pfad.name.lower():
                if "eigene" not in knoten:
                    knoten["eigene"] = eintrag(self, "Eigene Dateien")
                    knoten["eigene"].setExpanded(True)
                eintrag(knoten["eigene"], pfad.name, f"datei:{pfad}")
        for l in BIB.values():
            if genre not in ("Alle Genres", l.genre) or suche not in l.name.lower():
                continue
            if l.genre not in knoten:
                knoten[l.genre] = eintrag(self, f"{l.genre}  ·  {l.bpm} BPM")
            k = (l.genre, l.kategorie)
            if k not in knoten:
                knoten[k] = eintrag(knoten[l.genre], l.kategorie)
            eintrag(knoten[k], l.name, l.id)
        if genre != "Alle Genres" or suche:
            self.expandAll()

    def startDrag(self, _):
        quelle = self.currentItem() and self.currentItem().data(0, Qt.ItemDataRole.UserRole)
        if quelle:
            daten = QMimeData()
            daten.setData(MIME, quelle.encode())
            zug = QDrag(self)
            zug.setMimeData(daten)
            zug.exec(Qt.DropAction.CopyAction)


class Playlist(QWidget):
    geaendert = pyqtSignal()
    springen = pyqtSignal(float)

    def __init__(self, fenster):
        super().__init__()
        self.f = fenster
        self.takt_px = 48
        self.zeiger = 0.0
        self.zug = None
        self.setAcceptDrops(True)

    def anpassen(self):
        self.setMinimumSize(KOPF + max(64, self.f.song.takte() + 16) * self.takt_px, LINEAL + songmod.KANAELE * ZEILE)
        self.update()

    def zeiger_setzen(self, takt):
        """Nur die Streifen am alten und neuen Zeigerplatz neu zeichnen."""
        for t in (self.zeiger, takt):
            self.update(QRect(int(KOPF + t * self.takt_px) - 9, 0, 18, self.height()))
        self.zeiger = takt

    def ort(self, p):
        return int((p.y() - LINEAL) // ZEILE), int((p.x() - KOPF) // self.takt_px)

    def paintEvent(self, e):
        s, m, tp = self.f.song, QPainter(self), self.takt_px
        sicht = e.rect()
        m.fillRect(sicht, QColor("#262d34"))
        for i, kanal in enumerate(s.kanaele):
            y = LINEAL + i * ZEILE
            if i % 2:
                m.fillRect(KOPF, y, self.width(), ZEILE, QColor("#2a323a"))
            m.fillRect(0, y + 1, KOPF - 3, ZEILE - 2, QColor(FARBEN[i]).darker(190))
            m.fillRect(0, y + 1, 5, ZEILE - 2, QColor(FARBEN[i]))
            m.setPen(QColor("#e8eef5"))
            m.drawText(12, y + 27, kanal.name)
            m.setPen(QColor("#1b2026"))
            m.drawLine(0, y + ZEILE, self.width(), y + ZEILE)
        m.fillRect(0, 0, self.width(), LINEAL, QColor("#1e2328"))
        erster = max(0, (sicht.left() - KOPF) // tp - 4)
        for t in range(erster, (sicht.right() - KOPF) // tp + 2):
            x = KOPF + t * tp
            m.setPen(QColor("#161a1f" if t % 4 == 0 else "#323b44"))
            m.drawLine(x, LINEAL, x, self.height())
            if t % 4 == 0:
                m.setPen(QColor("#8c99a6"))
                m.drawText(x + 3, 16, str(t + 1))
        for c in s.clips:
            r = QRectF(KOPF + c.start * tp + 1, LINEAL + c.spur * ZEILE + 2, c.takte * tp - 2, ZEILE - 4)
            if not r.intersects(QRectF(sicht)):
                continue
            farbe = QColor(FARBEN[c.spur])
            m.fillRect(r, farbe.darker(260))
            m.fillRect(QRectF(r.x(), r.y(), r.width(), 14), farbe.darker(120))
            m.setPen(QColor("white"))
            m.drawText(QRectF(r.x() + 3, r.y(), r.width() - 4, 14), Qt.AlignmentFlag.AlignVCenter, s.name(c.quelle))
            welle = self.f.welle(c.quelle)
            m.setPen(farbe.lighter(140))
            mitte, hoehe = r.y() + 14 + (r.height() - 14) / 2, (r.height() - 16) / 2
            if welle is None:
                continue
            quell = max(1, self.f.laenge(c.quelle))
            links = max(0, int(sicht.left() - r.x()) - 2) & ~1
            for x in range(links, min(int(r.width()), int(sicht.right() - r.x()) + 3), 2):
                a = welle[int(x / tp / quell * welle.size) % welle.size] * hoehe
                m.drawLine(QPointF(r.x() + x, mitte - a), QPointF(r.x() + x, mitte + a + 0.5))
        x = KOPF + self.zeiger * tp
        gruen = QColor("#39ff14")
        m.setPen(QPen(gruen, 2))
        m.drawLine(QPointF(x, 0), QPointF(x, self.height()))
        m.setBrush(gruen)
        m.drawPolygon(QPolygonF([QPointF(x - 6, 0), QPointF(x + 6, 0), QPointF(x, 10)]))

    # Maus: ziehen = verschieben (Strg = kopieren), rechts = löschen, Kante rechts = Länge, Lineal = springen
    def mousePressEvent(self, e):
        p = e.position()
        if p.y() < LINEAL:
            self.springen.emit(max(0.0, (p.x() - KOPF) / self.takt_px))
            return
        spur, takt = self.ort(p)
        c = self.f.song.clip_bei(spur, takt) if p.x() >= KOPF else None
        if not c:
            return
        if e.button() == Qt.MouseButton.RightButton:
            self.f.song.clips.remove(c)
            self.geaendert.emit()
            return
        kante = KOPF + (c.start + c.takte) * self.takt_px - p.x() < 8
        if e.modifiers() & Qt.KeyboardModifier.ControlModifier:
            c = Clip(**asdict(c))
        else:
            self.f.song.clips.remove(c)
        self.zug = (c, takt - c.start, kante, Clip(**asdict(c)))

    def mouseMoveEvent(self, e):
        if not self.zug:
            return
        c, versatz, kante, _ = self.zug
        spur, takt = self.ort(e.position())
        if kante:
            c.takte = max(1, takt - c.start + 1)
        else:
            c.spur, c.start = min(songmod.KANAELE - 1, max(0, spur)), max(0, takt - versatz)
        if c not in self.f.song.clips:
            self.f.song.clips.append(c)
        self.update()

    def mouseReleaseEvent(self, _):
        if not self.zug:
            return
        c = self.zug[0]
        self.zug = None
        if c in self.f.song.clips:
            self.f.song.clips.remove(c)
        self.f.song.setzen(c)
        self.geaendert.emit()

    def dragEnterEvent(self, e):
        if e.mimeData().hasFormat(MIME) or e.mimeData().hasUrls():
            e.acceptProposedAction()

    dragMoveEvent = dragEnterEvent

    def dropEvent(self, e):
        spur, takt = self.ort(e.position())
        if not (0 <= spur < songmod.KANAELE):
            return
        d = e.mimeData()
        if d.hasFormat(MIME):
            quellen = [bytes(d.data(MIME)).decode()]
        else:
            quellen = [f"datei:{u.toLocalFile()}" for u in d.urls()
                       if u.toLocalFile().lower().endswith(ENDUNGEN)]
        takt = max(0, takt)
        for q in quellen:
            def ablegen(q=q):
                nonlocal takt
                leer = not self.f.song.clips
                if leer and q in BIB:  # erster Loop gibt das Tempo vor
                    self.f.bpm.setValue(BIB[q].bpm)
                laenge = self.f.song.laenge(q)
                self.f.song.setzen(Clip(spur, takt, laenge, q))
                takt += laenge
            self.f.versuchen(ablegen)
        e.acceptProposedAction()
        self.geaendert.emit()


class Fenster(QMainWindow):
    berechnet = pyqtSignal(object, object)

    def melden(self, text):
        self.statusBar().showMessage(text, 8000)

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Visual Death BeatStudio")
        self.resize(1500, 920)
        self.song = Song()
        self.sink = None
        self.daten = b""
        self.audio = np.zeros((0, 2))
        self.pos = 0
        self._wellen = {}
        self._laengen = {}
        self.rechnet = self.veraltet = False
        self.berechnet.connect(self.uebernehmen)
        self.sequencer = None
        self.letzter_text = ""

        leiste = QFrame()
        leiste.setObjectName("leiste")
        h = QHBoxLayout(leiste)

        def knopf(text, aktion, tip=""):
            b = QPushButton(text)
            b.clicked.connect(lambda: aktion())
            b.setToolTip(tip)
            h.addWidget(b)
            return b

        self.play = knopf("▶", self.umschalten, "Abspielen / Pause (Leertaste)")
        knopf("■", self.stopp, "Stopp, zurück zum Anfang")
        h.addWidget(QLabel("BPM"))
        self.bpm = QSpinBox()
        self.bpm.setRange(60, 220)
        self.bpm.setValue(self.song.bpm)
        self.bpm.setKeyboardTracking(False)
        self.bpm.valueChanged.connect(self.tempo)
        h.addWidget(self.bpm)
        self.zeit = QLabel("001:1  00:00")
        self.zeit.setObjectName("zeit")
        h.addWidget(self.zeit)
        pegel = QVBoxLayout()
        self.pegel = [QProgressBar() for _ in range(2)]
        for p in self.pegel:
            p.setRange(0, 100)
            p.setTextVisible(False)
            p.setFixedSize(140, 7)
            pegel.addWidget(p)
        h.addLayout(pegel)
        self.status = QLabel()
        h.addWidget(self.status)
        h.addStretch()
        self.sing_knopf = knopf("🎤 Text singen", self.singen_dialog, "Eigenen Songtext singen lassen")
        self.ki_knopf = knopf("✨ KI-Composer", self.composer, "Aus Text einen Song bauen (Claude-Abo)")
        knopf("Pattern-Editor", self.pattern_editor, "Eigenen Beat im Step-Sequencer bauen")
        knopf("Neu", lambda: self.laden(Song()))
        knopf("Öffnen", self.oeffnen)
        knopf("Speichern", self.speichern)
        knopf("Export MP3/WAV", self.export)
        knopf(f"⟳ {__version__}", lambda: update_ui.suchen(self, self.melden, laut=True), "Nach Updates suchen")

        links = QWidget()
        lv = QVBoxLayout(links)
        self.suche = QLineEdit(placeholderText="Loop suchen …")
        self.genre = QComboBox()
        self.genre.addItems(["Alle Genres", *loops.GENRES])
        self.browser = Browser()
        self.suche.textChanged.connect(self.filtern)
        self.genre.currentTextChanged.connect(self.filtern)
        self.browser.vorhoeren.connect(self.vorhoeren)
        ordner = QPushButton("Eigenen Ordner hinzufügen")
        ordner.clicked.connect(self.ordner)
        for w in (QLabel(f"{len(BIB)} Loops · Doppelklick = Vorhören"), self.suche, self.genre, self.browser, ordner):
            lv.addWidget(w)

        self.playlist = Playlist(self)
        self.playlist.geaendert.connect(self.neu)
        self.playlist.springen.connect(self.springen)
        rollen = QScrollArea()
        rollen.setWidget(self.playlist)
        rollen.setWidgetResizable(True)
        self.pult = QScrollArea()
        self.pult.setWidgetResizable(True)
        self.pult.setMinimumHeight(330)

        rechts = QSplitter(Qt.Orientation.Vertical)
        rechts.addWidget(rollen)
        rechts.addWidget(self.pult)
        rechts.setSizes([520, 340])
        teiler = QSplitter()
        teiler.addWidget(links)
        teiler.addWidget(rechts)
        teiler.setSizes([270, 1230])
        wurzel = QWidget()
        v = QVBoxLayout(wurzel)
        v.setContentsMargins(0, 0, 0, 0)
        v.addWidget(leiste)
        v.addWidget(teiler, 1)
        self.setCentralWidget(wurzel)

        QShortcut(QKeySequence("Space"), self, self.umschalten)
        self.takt = QTimer(self)
        self.takt.timeout.connect(self.fuettern)
        self.spaeter = QTimer(self, singleShot=True, interval=150)  # Reglerbewegungen bündeln
        self.spaeter.timeout.connect(self.neu)
        self.filtern()
        self.laden(self.demo())

    @staticmethod
    def demo():
        s = Song(bpm=124)
        for spur, kat, ab in ((0, "Drums", 0), (2, "Bass", 4), (3, "Melodie", 8), (4, "Pads", 8)):
            for start in range(ab, 16, loops.TAKTE[kat]):
                s.setzen(Clip(spur, start, loops.TAKTE[kat], f"House/{kat}/0"))
        s.setzen(Clip(6, 6, 2, "House/FX/0"))
        s.kanaele[3].echo, s.kanaele[4].hall = 0.35, 0.5
        return s

    def mischpult(self):
        w = QWidget()
        h = QHBoxLayout(w)
        h.setSpacing(3)
        for i, k in enumerate([*self.song.kanaele, None]):
            rahmen = QFrame()
            rahmen.setObjectName("kanal")
            g = QGridLayout(rahmen)
            g.setContentsMargins(4, 4, 4, 4)
            titel = QLineEdit(k.name) if k else QLabel("MASTER")
            titel.setStyleSheet(f"border-top: 3px solid {FARBEN[i] if k else '#39ff14'};")
            titel.setAlignment(Qt.AlignmentFlag.AlignCenter)
            titel.setFixedWidth(88)
            g.addWidget(titel, 0, 0, 1, 2)
            if k:
                titel.textChanged.connect(lambda t, k=k: (setattr(k, "name", t), self.playlist.update()))
                for z, (text, feld, von) in enumerate((("Pan", "pan", -100), ("Echo", "echo", 0), ("Hall", "hall", 0))):
                    d = QDial()
                    d.setRange(von, 100)
                    d.setValue(round(getattr(k, feld) * 100))
                    d.setFixedSize(38, 38)
                    d.valueChanged.connect(lambda v, k=k, f=feld: self.regeln(k, f, v / 100))
                    g.addWidget(QLabel(text), z + 1, 0)
                    g.addWidget(d, z + 1, 1)
                for s, (text, feld) in enumerate((("M", "mute"), ("S", "solo"))):
                    b = QPushButton(text)
                    b.setCheckable(True)
                    b.setChecked(getattr(k, feld))
                    b.toggled.connect(lambda v, k=k, f=feld: self.regeln(k, f, v))
                    g.addWidget(b, 4, s)
            fader = QSlider(Qt.Orientation.Vertical)
            fader.setRange(0, 100)
            fader.setValue(round((k.laut if k else self.song.master) * 100))
            fader.setMinimumHeight(90)
            ziel, feld = (k, "laut") if k else (self.song, "master")
            fader.valueChanged.connect(lambda v, z=ziel, f=feld: self.regeln(z, f, v / 100))
            g.addWidget(fader, 5, 0, 1, 2, Qt.AlignmentFlag.AlignHCenter)
            if not k:
                g.setRowStretch(5, 1)
            h.addWidget(rahmen)
        h.addStretch()
        self.pult.setWidget(w)

    def regeln(self, ziel, feld, wert):
        setattr(ziel, feld, wert)
        self.spaeter.start()

    def filtern(self, *_):
        self.browser.fuellen(self.suche.text(), self.genre.currentText())

    def welle(self, quelle):
        return self._wellen.get((quelle, self.song.bpm))  # None, solange noch gerechnet wird

    def laenge(self, quelle):
        schluessel = (quelle, self.song.bpm)
        if schluessel not in self._laengen:
            self._laengen[schluessel] = self.song.laenge(quelle)
        return self._laengen[schluessel]

    def laden(self, s):
        self.stopp()
        self.song = s
        self._wellen.clear()
        self._laengen.clear()
        self.audio, self.daten = np.zeros((0, 2)), b""  # alten Song nicht weiterspielen
        self.bpm.blockSignals(True)
        self.bpm.setValue(s.bpm)
        self.bpm.blockSignals(False)
        self.mischpult()
        self.neu()

    def tempo(self, wert):
        self.song.bpm = wert
        self.neu()

    def neu(self):
        """Neu berechnen, ohne das Fenster zu blockieren. Änderungen währenddessen folgen danach."""
        self.playlist.anpassen()
        if self.rechnet:
            self.veraltet = True
            return
        self.rechnet, self.veraltet = True, False
        self.status.setText("⏳ berechne …")
        stand = copy.deepcopy(self.song)

        def arbeit():
            try:
                self.berechnet.emit(berechnen(stand), None)
            except Exception as e:
                self.berechnet.emit(None, e)

        threading.Thread(target=arbeit, daemon=True).start()

    def uebernehmen(self, ergebnis, fehler):
        self.rechnet = False
        self.status.setText("")
        if ergebnis:
            self.audio, self.daten, wellen = ergebnis
            self._wellen.update(wellen)
            if self.pos >= len(self.daten):
                self.pos = 0
        if self.veraltet:
            self.neu()
        self.playlist.update()
        self.anzeige()
        if fehler:
            QMessageBox.warning(self, "Fehler", str(fehler))

    # --- Wiedergabe ---
    def _sink(self):
        fmt = QAudioFormat()
        fmt.setSampleRate(RATE)
        fmt.setChannelCount(2)
        fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
        sink = QAudioSink(QMediaDevices.defaultAudioOutput(), fmt)
        sink.setBufferSize(RATE * 4 // 4)  # 0,25 s Reserve gegen Aussetzer
        return sink

    def umschalten(self):
        if self.sink:
            self.pause()
            return
        if not self.daten:
            return
        self.sink = self._sink()
        self.ausgabe = self.sink.start()
        if self.sink.error() != QAudio.Error.NoError:
            self.sink = None
            QMessageBox.warning(self, "Audio", "Kein Audioausgang verfügbar.")
            return
        self.play.setText("❚❚")
        self.takt.start(30)

    def pause(self):
        if self.sink:
            self.takt.stop()
            self.sink.stop()
            self.sink = None
        self.play.setText("▶")
        for p in self.pegel:
            p.setValue(0)

    def stopp(self):
        self.pause()
        self.pos = 0
        if hasattr(self, "playlist"):
            self.anzeige()

    def springen(self, takt):
        pos = int(takt * RATE * 240 / self.song.bpm) * 4
        if pos < len(self.daten):
            self.pos = pos
            self.anzeige()

    def fuettern(self):
        if not self.daten:
            self.stopp()
            return
        frei = self.sink.bytesFree() & ~3
        while frei > 0:
            n = self.ausgabe.write(self.daten[self.pos:self.pos + frei])
            if n <= 0:
                break
            self.pos = (self.pos + n) % len(self.daten)
            frei -= n
        self.anzeige()

    def anzeige(self):
        puffer = self.sink.bufferSize() - self.sink.bytesFree() if self.sink else 0
        frame = ((self.pos - puffer) % len(self.daten)) // 4 if self.daten else 0
        schlaege = frame / RATE * self.song.bpm / 60
        sek = int(frame / RATE)
        self.zeit.setText(f"{int(schlaege // 4) + 1:03d}:{int(schlaege % 4) + 1}  {sek // 60:02d}:{sek % 60:02d}")
        self.playlist.zeiger_setzen(schlaege / 4)
        if self.sink:
            stueck = self.audio[frame:frame + 2048]
            for i, p in enumerate(self.pegel):
                p.setValue(int(np.abs(stueck[:, i]).max() * 100) if len(stueck) else 0)

    def vorhoeren(self, quelle):
        def tun():
            self.pause()
            if getattr(self, "probe", None):
                self.probe.stop()
            a = self.song.audio(quelle)
            if quelle in BIB:
                a = loops.erzeugen(BIB[quelle], BIB[quelle].bpm)
            self.probe_daten = engine.pcm16(np.repeat(a[:RATE * 20, None], 2, axis=1))
            self.probe = self._sink()
            self.probe.setBufferSize(len(self.probe_daten))
            self.probe.start().write(self.probe_daten)
        self.versuchen(tun)

    # --- KI ---
    def composer(self):
        d = QDialog(self)
        d.setWindowTitle("KI-Composer")
        d.resize(560, 460)
        v = QVBoxLayout(d)
        stil = QLineEdit(placeholderText="Stil, z. B. düsterer Synthwave mit Chor")
        text = QPlainTextEdit(placeholderText="Songtext oder Beschreibung …")
        ok = QPushButton("Song bauen (ersetzt die Playlist)")
        ok.clicked.connect(d.accept)
        for w in (QLabel("Claude plant Aufbau, Loops und Mix. Gesang gibt es nicht."), stil, text, ok):
            v.addWidget(w)
        if not d.exec() or not (text.toPlainText().strip() or stil.text().strip()):
            return
        def weiter(antwort):
            if QMessageBox.question(self, "KI", "Song ist fertig. Aktuelle Playlist ersetzen?") == \
                    QMessageBox.StandardButton.Yes:
                self.versuchen(lambda: self.laden(ki.zu_song(antwort)))

        self.ki_fragen(ki.auftrag(text.toPlainText()[:8000], stil.text()), self.ki_knopf, weiter)

    def ki_fragen(self, frage, knopf, weiter):
        """Fragt Claude über das Abo, ohne das Fenster zu blockieren."""
        programm = shutil.which("claude")
        if not programm:
            QMessageBox.warning(self, "KI", "Claude Code (Befehl „claude“) wurde nicht gefunden.")
            return
        titel = knopf.text()
        umgebung = QProcessEnvironment.systemEnvironment()
        umgebung.remove("ANTHROPIC_API_KEY")  # immer über das Abo

        def fertig(code, antwort, fehler):
            knopf.setEnabled(True)
            knopf.setText(titel)
            if code:
                QMessageBox.warning(self, "KI", (fehler or antwort or "Abgebrochen (Zeitlimit).")[-600:])
            else:
                weiter(antwort)

        knopf.setEnabled(False)
        knopf.setText("KI komponiert …")
        p = self.starten(programm, ki.argumente(), tempfile.gettempdir(), fertig, 420_000, umgebung)
        p.write(frage.encode())
        p.closeWriteChannel()

    def starten(self, programm, argumente, ordner, fertig, zeitlimit_ms, umgebung=None, zeile=None):
        """Startet ein Programm im Hintergrund; fertig(code, ausgabe, fehler) kommt danach."""
        p = QProcess(self)
        if umgebung:
            p.setProcessEnvironment(umgebung)
        p.setWorkingDirectory(ordner)
        uhr = QTimer(p, singleShot=True)
        uhr.timeout.connect(p.kill)
        ausgabe = bytearray()

        def lesen():
            neu = bytes(p.readAllStandardOutput())
            ausgabe.extend(neu)
            if zeile and neu.strip():
                zeile(neu.decode(errors="replace").strip().splitlines()[-1])

        def ende(code, status):
            uhr.stop()
            lesen()
            fehler = bytes(p.readAllStandardError()).decode(errors="replace")
            p.deleteLater()
            if status != QProcess.ExitStatus.NormalExit:
                code = code or 1
            fertig(code, ausgabe.decode(errors="replace"), fehler)

        p.readyReadStandardOutput.connect(lesen)
        p.finished.connect(ende)
        p.start(programm, argumente)
        uhr.start(zeitlimit_ms)
        return p

    # --- Gesang ---
    def singen_dialog(self):
        d = QDialog(self)
        d.setWindowTitle("Text singen lassen")
        d.resize(620, 560)
        v = QVBoxLayout(d)
        text = QPlainTextEdit(self.letzter_text)
        text.setPlaceholderText("Dein Songtext, eine Zeile je Gesangszeile …")
        stil = QLineEdit(placeholderText="Stil, z. B. langsame Ballade / treibender Synthwave")
        wahl = QHBoxLayout()
        felder = []
        for titel, werte in (("Sprache", vortrag.SPRACHEN), ("Stimme", vortrag.STIMMEN), ("Chor", vortrag.CHOR)):
            box = QComboBox()
            box.addItems(list(werte))
            wahl.addWidget(QLabel(titel))
            wahl.addWidget(box)
            felder.append(box)
        wahl.addStretch()
        ok = QPushButton("🎤 Song singen")
        ok.clicked.connect(d.accept)
        v.addWidget(QLabel("Claude komponiert die Melodie, gesungen wird auf deinem Rechner (elektronischer Klang)."))
        v.addWidget(text, 1)
        v.addWidget(stil)
        v.addLayout(wahl)
        v.addWidget(ok)
        if not d.exec() or not text.toPlainText().strip():
            return
        self.letzter_text = text.toPlainText()
        sprache, stimme, chor = vortrag.SPRACHEN[felder[0].currentText()], felder[1].currentText(), \
            felder[2].currentText()

        def vorbereiten():
            zeilen = vortrag.silben(self.letzter_text, sprache)

            def weiter(antwort):
                self.versuchen(lambda: self.vortragen(
                    {"partitur": vortrag.partitur(antwort, zeilen), "stimme": stimme, "chor": chor,
                     "sprache": sprache}))

            self.ki_fragen(vortrag.auftrag(zeilen, stil.text()), self.sing_knopf, weiter)

        self.versuchen(vorbereiten)

    def vortragen(self, auftrag):
        name = re.sub(r"[^\w-]+", "-", auftrag["partitur"]["titel"]).strip("-") or "Song"
        basis = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.MusicLocation))
        ziel = basis / "BeatStudio" / f"{name}-{time.strftime('%Y%m%d-%H%M%S')}"
        ziel.mkdir(parents=True)
        datei = ziel / "auftrag.json"
        datei.write_text(json.dumps(auftrag, ensure_ascii=False), encoding="utf-8")

        def fertig(code, ausgabe, fehler):
            self.sing_knopf.setEnabled(True)
            self.sing_knopf.setText("🎤 Text singen")
            if code:
                QMessageBox.warning(self, "Gesang", fehler[-600:] or "Abgebrochen (Zeitlimit).")
            elif QMessageBox.question(self, "Gesang", f"Dein Song ist fertig:\n{ziel}/song.mp3\n\n"
                                      "In die Playlist laden (ersetzt die aktuelle)?") == \
                    QMessageBox.StandardButton.Yes:
                self.versuchen(lambda: self.laden(Song.laden(ziel / "song.vdbs")))

        self.sing_knopf.setEnabled(False)
        self.sing_knopf.setText("🎤 singt …")
        self.starten(sys.executable, ["-W", "ignore", "-m", "beatstudio.vortrag", str(datei), str(ziel)],
                     str(Path(__file__).resolve().parent.parent), fertig, 900_000,
                     zeile=lambda z: z.startswith("FERTIG") or self.sing_knopf.setText(f"🎤 {z}"))

    # --- Dateien ---
    def ordner(self):
        pfad = QFileDialog.getExistingDirectory(self, "Ordner mit Loops")
        if pfad:
            neu = sorted(p for p in Path(pfad).rglob("*") if p.suffix.lower() in ENDUNGEN)
            self.browser.ordner = sorted({*self.browser.ordner, *neu})
            self.filtern()

    def pattern_editor(self):
        self.pause()
        s = Sequencer()
        s.setWindowTitle("Pattern-Editor")
        b = QPushButton("➜ Als Pattern in die Playlist")
        s.centralWidget().layout().addWidget(b)

        def uebernehmen():
            if s.sink:
                s.stoppen()
            self.song.patterns.append(asdict(s.pattern))
            nr = len(self.song.patterns) - 1
            frei = next((i for i in range(songmod.KANAELE) if not any(c.spur == i for c in self.song.clips)), 0)
            self.song.setzen(Clip(frei, 0, 4, f"pattern:{nr}"))
            s.close()
            self.neu()

        b.clicked.connect(uebernehmen)
        self.sequencer = s
        s.show()

    def speichern(self):
        pfad, _ = QFileDialog.getSaveFileName(self, "Projekt speichern", "song.vdbs", "BeatStudio (*.vdbs)")
        if pfad:
            self.versuchen(lambda: self.song.speichern(pfad))

    def oeffnen(self):
        pfad, _ = QFileDialog.getOpenFileName(self, "Projekt öffnen", "", "BeatStudio (*.vdbs)")
        if pfad:
            self.versuchen(lambda: self.laden(Song.laden(pfad)))

    def export(self):
        if self.rechnet:
            QMessageBox.information(self, "Export", "Der Song wird noch berechnet, gleich noch einmal versuchen.")
            return
        if not self.daten:
            return
        pfad, _ = QFileDialog.getSaveFileName(self, "Export", "song.mp3", "Audio (*.mp3 *.wav)")
        if pfad:
            self.versuchen(lambda: songmod.exportieren(pfad, self.audio))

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
    QTimer.singleShot(5000, lambda: update_ui.suchen(f, f.melden))
    code = app.exec()
    if getattr(f, "neustart", False):  # nach dem Update mit dem neuen Code neu starten
        os.environ["PYTHONPATH"] = str(Path(__file__).resolve().parent.parent)
        os.execv(sys.executable, [sys.executable, "-m", "beatstudio"])
    sys.exit(code)
