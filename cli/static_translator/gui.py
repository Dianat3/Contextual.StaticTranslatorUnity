"""
gui.py — Interfaz gráfica PyQt6 (NatsukiCLI) para StaticTranslatorUnity.
"""
from __future__ import annotations

import io
import json
import math
import os
import queue
import re
import subprocess
import sys
import threading
from pathlib import Path

from PyQt6.QtCore import Qt, QPoint, QRectF, QSize, QTimer, pyqtSignal, QObject
from PyQt6.QtGui import (
    QColor,
    QFont,
    QIcon,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .icons import EMOJI_MAP, ensure_png, label_html, pixmap, set_btn_icon

LANG_OPTIONS_SRC = [
    ("日本語 (ja)", "ja"),
    ("English (en)", "en"),
    ("中文 (zh)", "zh"),
    ("한국어 (ko)", "ko"),
    ("Français (fr)", "fr"),
    ("Deutsch (de)", "de"),
    ("Русский (ru)", "ru"),
    ("Español (es)", "es"),
]

LANG_OPTIONS_TGT = [
    ("Español (es)", "es"),
    ("English (en)", "en"),
    ("Português (pt)", "pt"),
    ("Français (fr)", "fr"),
    ("Deutsch (de)", "de"),
    ("Italiano (it)", "it"),
]

DEFAULT_CONFIG = {
    "game_dir": "",
    "recent_games": [],
    "csv_path": "",
    "src_lang": "en",
    "tgt_lang": "es",
    "workers": 1,
    "lm_url": "http://localhost:1234/v1",
    "api_key": "",
    "model": "local-model",
    "batch_size": 20,
    "context": "",
    "lite": False,
    "custom_font": "",
    "font_scale": 1.0,
    "auto_fit": True,
    "strip_accents": False,
    "debug_log": False,
}


def _config_file_path() -> Path:
    base = Path(os.environ.get("APPDATA") or Path.home()) / "NatsukiCLI"
    base.mkdir(parents=True, exist_ok=True)
    return base / "config.json"


def _asset_path(name: str) -> Path:
    candidates = [
        Path(__file__).resolve().parent / "assets" / name,
        Path(getattr(sys, "_MEIPASS", "")) / "static_translator" / "assets" / name,
    ]
    for p in candidates:
        if p.is_file():
            return p
    return candidates[0]


def _load_pixmap(path: Path) -> QPixmap:
    pm = QPixmap(str(path))
    if not pm.isNull():
        return pm
    try:
        from PIL import Image

        im = Image.open(path).convert("RGBA")
        data = im.tobytes("raw", "RGBA")
        qimg = QImage(data, im.width, im.height, im.width * 4, QImage.Format.Format_RGBA8888)
        return QPixmap.fromImage(qimg.copy())
    except Exception:
        return QPixmap()


def _make_cat_pixmap(size: int = 28, stroke: str = "#E0368C", fill: str = "#FFFFFF") -> QPixmap:
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    s = size / 28.0
    path = QPainterPath()
    # Orejas + cabeza redondeada
    path.moveTo(5 * s, 11 * s)
    path.lineTo(6.5 * s, 4.5 * s)
    path.lineTo(11 * s, 8.5 * s)
    path.quadTo(14 * s, 7.8 * s, 17 * s, 8.5 * s)
    path.lineTo(21.5 * s, 4.5 * s)
    path.lineTo(23 * s, 11 * s)
    path.quadTo(25 * s, 14 * s, 24.5 * s, 18.5 * s)
    path.quadTo(23.5 * s, 24 * s, 14 * s, 24 * s)
    path.quadTo(4.5 * s, 24 * s, 3.5 * s, 18.5 * s)
    path.quadTo(3 * s, 14 * s, 5 * s, 11 * s)
    path.closeSubpath()

    p.setPen(QPen(QColor(stroke), 1.8 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.setBrush(QColor(fill))
    p.drawPath(path)

    # Ojos y boquita
    p.setBrush(QColor(stroke))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawEllipse(QRectF(9 * s, 13.5 * s, 2.3 * s, 2.5 * s))
    p.drawEllipse(QRectF(16.7 * s, 13.5 * s, 2.3 * s, 2.5 * s))

    p.setPen(QPen(QColor(stroke), 1.4 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawArc(QRectF(11.2 * s, 16.5 * s, 2.8 * s, 2.2 * s), 180 * 16, 180 * 16)
    p.drawArc(QRectF(14.0 * s, 16.5 * s, 2.8 * s, 2.2 * s), 180 * 16, 180 * 16)
    p.end()
    return pm


class _LogSignals(QObject):
    append_text = pyqtSignal(str)
    finished = pyqtSignal(str, bool)
    models_found = pyqtSignal(list, bool)
    conn_status = pyqtSignal(bool, str)


class _QueueWriter(io.TextIOBase):
    def __init__(self, sig: _LogSignals) -> None:
        self._sig = sig

    def write(self, s: str) -> int:
        if s:
            self._sig.append_text.emit(s)
        return len(s)

    def flush(self) -> None:
        pass


class GlassCard(QFrame):
    def __init__(self, parent: QWidget | None = None, radius: int = 16, dark: bool = False) -> None:
        super().__init__(parent)
        self.setObjectName("GlassCardDark" if dark else "GlassCard")
        self._radius = radius
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(22)
        shadow.setOffset(0, 4)
        shadow.setColor(QColor(150, 95, 165, 45))
        self.setGraphicsEffect(shadow)


class CharacterPanel(QWidget):
    """Muestra la mascota por encima del resto de widgets sin bloquear clics."""

    def __init__(self, pixmap: QPixmap, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._pixmap = pixmap
        self._beating = False
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick_beat)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def set_beating(self, active: bool) -> None:
        self._beating = active
        if active:
            self._phase = 0.0
            self._timer.start()
        else:
            self._timer.stop()
            self._phase = 0.0
            self.update()

    def _tick_beat(self) -> None:
        self._phase = (self._phase + 0.045) % 1.0
        self.update()

    def _heart_scale(self) -> float:
        if not self._beating:
            return 1.0
        # Doble latido (lub-dub) por ciclo
        t = self._phase
        p1 = math.exp(-((t - 0.14) / 0.065) ** 2) * 0.34
        p2 = math.exp(-((t - 0.32) / 0.075) ** 2) * 0.22
        return 1.0 + p1 + p2

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        y = 0
        if not self._pixmap.isNull():
            target_h = max(10, int((self.height() - 16) * 0.88))
            scaled = self._pixmap.scaledToHeight(
                target_h,
                Qt.TransformationMode.SmoothTransformation,
            )
            x = 0
            y = self.height() - scaled.height()
            p.drawPixmap(x, y, scaled)

        # Globito de corazón junto a la cabeza del personaje
        bx, by, bw, bh = 110, max(20, y + 18), 38, 34
        p.setPen(QPen(QColor(225, 220, 255, 235), 1.5))
        p.setBrush(QColor(246, 242, 255, 230))
        p.drawRoundedRect(QRectF(bx, by, bw, bh), 15, 15)

        hs = self._heart_scale()
        cx, cy = bx + bw / 2, by + bh / 2 + 2
        p.save()
        p.translate(cx, cy)
        p.scale(hs, hs)
        heart = QPainterPath()
        heart.moveTo(0, 6)
        heart.cubicTo(-10, -1, -9, -9, 0, -4)
        heart.cubicTo(9, -9, 10, -1, 0, 6)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#E84B9B" if hs > 1.08 else "#F06BB4"))
        p.drawPath(heart)
        p.restore()
        p.end()


class BorderOverlay(QWidget):
    """Dibuja borde.png sobre el marco y contenido sin bloquear clics."""

    def __init__(self, border_pixmap: QPixmap, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._pixmap = border_pixmap
        self._cached_size: QSize | None = None
        self._cached_pm: QPixmap | None = None
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def paintEvent(self, event) -> None:  # noqa: N802
        if self._pixmap.isNull():
            return
        cur_size = self.size()
        if self._cached_pm is None or self._cached_size != cur_size:
            self._cached_size = cur_size
            self._cached_pm = self._pixmap.scaled(
                cur_size,
                Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawPixmap(0, 0, self._cached_pm)
        p.end()


class SakuraCanvas(QWidget):
    """Contenedor raíz redondeado con fondo bg.png (Index 0)."""

    def __init__(self, bg_pixmap: QPixmap, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("SakuraCanvas")
        self._bg_pixmap = bg_pixmap
        self._cached_size: QSize | None = None
        self._cached_bg: QPixmap | None = None

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        clip = QPainterPath()
        clip.addRoundedRect(rect, 18, 18)
        p.setClipPath(clip)

        if not self._bg_pixmap.isNull():
            cur_size = self.size()
            if self._cached_bg is None or self._cached_size != cur_size:
                self._cached_size = cur_size
                self._cached_bg = self._bg_pixmap.scaled(
                    cur_size,
                    Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                    Qt.TransformationMode.SmoothTransformation,
                )
            x = (self.width() - self._cached_bg.width()) // 2
            y = (self.height() - self._cached_bg.height()) // 2
            p.drawPixmap(x, y, self._cached_bg)
        else:
            bg = QLinearGradient(0, 0, self.width(), self.height())
            bg.setColorAt(0.0, QColor("#E2ECFF"))
            bg.setColorAt(0.45, QColor("#EDD8FA"))
            bg.setColorAt(1.0, QColor("#FAD6EA"))
            p.fillRect(rect, bg)

        p.end()


QSS = """
* {
    font-family: "Segoe UI", "Yu Gothic UI", sans-serif;
    color: #362854;
}

#GlassCard {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 rgba(248, 245, 255, 218),
        stop:1 rgba(228, 226, 255, 200));
    border: 1.5px solid rgba(220, 228, 255, 230);
    border-radius: 16px;
}

#GlassCardDark {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 rgba(244, 242, 255, 212),
        stop:1 rgba(218, 216, 252, 198));
    border: 1.5px solid rgba(210, 222, 255, 225);
    border-radius: 16px;
}

QLabel#CardTitle {
    color: #5B3896;
    font-size: 12px;
    font-weight: 700;
    letter-spacing: 0.4px;
}

QLabel#SectionTitle {
    color: #52328C;
    font-size: 13px;
    font-weight: 700;
}

QLabel#FieldLabel {
    color: #3B2B5C;
    font-size: 12px;
    font-weight: 600;
}

QLabel#HintLabel {
    color: #6B5D8C;
    font-size: 11px;
}

QLabel#Sparkle {
    color: #9575FF;
    font-size: 14px;
    font-weight: 700;
}

QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {
    background-color: rgba(252, 251, 255, 238);
    border: 1.5px solid rgba(182, 178, 235, 210);
    border-radius: 10px;
    padding: 6px 10px;
    font-size: 12px;
    color: #2E214D;
    selection-background-color: #9F85FF;
}

QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {
    border: 1.5px solid #7C5CFF;
    background-color: #FFFFFF;
}

QLineEdit:disabled, QComboBox:disabled {
    background-color: rgba(232, 230, 248, 165);
    color: #8D84A8;
}

QComboBox::drop-down {
    border: none;
    width: 26px;
}

QComboBox::down-arrow {
    image: url(__ARROW_DOWN__);
    width: 11px;
    height: 11px;
}

QSpinBox, QDoubleSpinBox {
    padding-right: 26px;
}

QSpinBox::up-button, QDoubleSpinBox::up-button {
    subcontrol-origin: border;
    subcontrol-position: top right;
    width: 24px;
    border-left: 1px solid rgba(182, 178, 235, 160);
    border-top-right-radius: 9px;
    background-color: rgba(240, 236, 255, 210);
    margin: 1px 1px 0px 0px;
}

QSpinBox::down-button, QDoubleSpinBox::down-button {
    subcontrol-origin: border;
    subcontrol-position: bottom right;
    width: 24px;
    border-left: 1px solid rgba(182, 178, 235, 160);
    border-top: 1px solid rgba(182, 178, 235, 120);
    border-bottom-right-radius: 9px;
    background-color: rgba(240, 236, 255, 210);
    margin: 0px 1px 1px 0px;
}

QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover,
QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover {
    background-color: #E2D9FF;
}

QSpinBox::up-button:pressed, QDoubleSpinBox::up-button:pressed,
QSpinBox::down-button:pressed, QDoubleSpinBox::down-button:pressed {
    background-color: #CFC2FF;
}

QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {
    image: url(__ARROW_UP__);
    width: 10px;
    height: 10px;
}

QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {
    image: url(__ARROW_DOWN__);
    width: 10px;
    height: 10px;
}

QComboBox QAbstractItemView {
    background-color: #F8F6FF;
    border: 1px solid #BEB8F0;
    selection-background-color: #DFD8FF;
    selection-color: #2E214D;
    outline: 0;
}

QCheckBox {
    spacing: 8px;
    font-size: 11.5px;
    font-weight: 700;
    color: #46326E;
}

QCheckBox::indicator {
    width: 17px;
    height: 17px;
    border-radius: 5px;
    border: 1.5px solid #8A6CE8;
    background-color: rgba(255, 255, 255, 235);
}

QCheckBox::indicator:checked {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #7F6BFF, stop:1 #D45AB8);
    border: 1.5px solid #6845C8;
    image: url(__CHECK__);
}

QProgressBar#GameProgress {
    background-color: rgba(255, 255, 255, 232);
    border: 1.5px solid #C6BEFA;
    border-radius: 10px;
    text-align: center;
    font-size: 12px;
    font-weight: 700;
    color: #3D246E;
    min-height: 34px;
    max-height: 36px;
}

QProgressBar#GameProgress::chunk {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #9C7BFF, stop:1 #EC67B4);
    border-radius: 8px;
}

QPlainTextEdit#LogBox {
    background-color: rgba(38, 30, 74, 214);
    border: 1.5px solid rgba(170, 182, 255, 175);
    border-radius: 12px;
    padding: 10px;
    color: #EFEAFF;
    font-family: "Consolas", "Cascadia Mono", monospace;
    font-size: 11px;
}

QPushButton#PinkButton {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #7B6DFF,
        stop:0.52 #B865DB,
        stop:1 #EB63B2);
    border: 1.5px solid #F2EEFF;
    border-radius: 14px;
    color: #FFFFFF;
    font-size: 14px;
    font-weight: 800;
    padding: 10px 22px;
    letter-spacing: 0.6px;
}

QPushButton#PinkButton:hover {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #8D80FF,
        stop:0.52 #C576E6,
        stop:1 #F573BE);
}

QPushButton#PinkButton:pressed {
    background-color: #6E52D6;
}

QPushButton#CancelButton {
    background-color: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #FF8FA3,
        stop:1 #D6456B);
    border: 1.5px solid #FFFFFF;
    border-radius: 14px;
    color: #FFFFFF;
    font-size: 14px;
    font-weight: 800;
    padding: 10px 22px;
}

QPushButton#GlassButton {
    background-color: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 rgba(252, 250, 255, 238),
        stop:1 rgba(226, 224, 252, 225));
    border: 1.5px solid rgba(186, 184, 240, 225);
    border-radius: 12px;
    color: #4B327D;
    font-size: 12px;
    font-weight: 700;
    padding: 7px 14px;
}

QPushButton#GlassButton:hover {
    background-color: #FFFFFF;
    border: 1.5px solid #7C5CFF;
}

QPushButton#IconButton {
    background-color: rgba(248, 246, 255, 230);
    border: 1px solid rgba(180, 178, 238, 210);
    border-radius: 9px;
    color: #5B3896;
    font-size: 13px;
    font-weight: 700;
    padding: 5px 9px;
}

QPushButton#IconButton:hover {
    background-color: #EFEAFF;
    border: 1px solid #7C5CFF;
}

QPushButton#TitleBtn {
    background-color: rgba(245, 242, 255, 195);
    border: 1px solid rgba(200, 205, 255, 230);
    border-radius: 13px;
    color: #432B73;
    font-size: 12px;
    font-weight: 700;
}

QPushButton#TitleBtn:hover {
    background-color: #FFFFFF;
    color: #6B46C1;
}

QPushButton#TitleCloseBtn {
    background-color: rgba(245, 242, 255, 195);
    border: 1px solid rgba(200, 205, 255, 230);
    border-radius: 13px;
    color: #432B73;
    font-size: 13px;
    font-weight: 700;
}

QPushButton#TitleCloseBtn:hover {
    background-color: #E8558B;
    color: #FFFFFF;
}

QFrame#InfoBanner {
    background-color: rgba(238, 235, 255, 210);
    border: 1px solid rgba(182, 178, 240, 210);
    border-radius: 10px;
}

QScrollArea {
    background: transparent;
    border: none;
}
"""


class StaticTranslatorWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("NatsukiCLI")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(1260, 744)

        self._drag_pos: QPoint | None = None
        self._running = False
        self._raw_log_chunks: list[str] = []
        self._cancelled = False
        self._proc: subprocess.Popen | None = None
        self._cfg = self._load_config()

        self._signals = _LogSignals()
        self._signals.append_text.connect(self._append_log)
        self._signals.finished.connect(self._on_process_finished)
        self._signals.models_found.connect(self._on_models_found)
        self._signals.conn_status.connect(self._on_conn_status)

        icon_pm = _load_pixmap(_asset_path("icono.png"))
        self._app_icon_pm = icon_pm if not icon_pm.isNull() else _make_cat_pixmap(256)
        self.setWindowIcon(QIcon(self._app_icon_pm))

        self._build_ui()
        self._apply_config_to_ui()
        self._detect_models(silent=True)

    # ------------------------------------------------------------------ #
    # Config persistence                                                  #
    # ------------------------------------------------------------------ #

    def _load_config(self) -> dict:
        cfg = dict(DEFAULT_CONFIG)
        p = _config_file_path()
        if p.is_file():
            try:
                loaded = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    cfg.update(loaded)
            except Exception:
                pass
        return cfg

    def _save_config(self) -> None:
        self._collect_ui_to_config()
        try:
            _config_file_path().write_text(
                json.dumps(self._cfg, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        except Exception:
            pass

    def _collect_ui_to_config(self) -> None:
        game = self.cb_game.currentText().strip()
        self._cfg["game_dir"] = game
        if game:
            recents = [g for g in self._cfg.get("recent_games", []) if g != game]
            recents.insert(0, game)
            self._cfg["recent_games"] = recents[:8]
        self._cfg["csv_path"] = self.ent_csv.text().strip()
        self._cfg["src_lang"] = self.cb_src.currentData() or self.cb_src.currentText().strip() or "en"
        self._cfg["tgt_lang"] = self.cb_tgt.currentData() or self.cb_tgt.currentText().strip() or "es"
        self._cfg["workers"] = self.sp_workers.value()
        self._cfg["lm_url"] = self.ent_lm_url.text().strip() or DEFAULT_CONFIG["lm_url"]
        self._cfg["api_key"] = self.ent_api_key.text()
        self._cfg["model"] = self.cb_model.currentText().strip() or "local-model"
        self._cfg["batch_size"] = self.sp_batch.value()
        self._cfg["context"] = self.ent_context.text().strip()
        self._cfg["lite"] = self.chk_lite.isChecked()
        self._cfg["custom_font"] = self.ent_font.text().strip()
        self._cfg["font_scale"] = round(self.sp_font_scale.value(), 2)
        self._cfg["auto_fit"] = self.chk_auto_fit.isChecked()
        self._cfg["strip_accents"] = self.chk_strip_accents.isChecked()
        self._cfg["debug_log"] = self.chk_debug_log.isChecked()

    def _apply_config_to_ui(self) -> None:
        self.cb_game.clear()
        for g in self._cfg.get("recent_games", []):
            self.cb_game.addItem(g)
        self.cb_game.setEditText(self._cfg.get("game_dir", ""))
        self.ent_csv.setText(self._cfg.get("csv_path", ""))

        self._select_combo_data(self.cb_src, self._cfg.get("src_lang", "en"))
        self._select_combo_data(self.cb_tgt, self._cfg.get("tgt_lang", "es"))
        self.sp_workers.setValue(int(self._cfg.get("workers", 1)))

        self.ent_lm_url.setText(self._cfg.get("lm_url", DEFAULT_CONFIG["lm_url"]))
        self.ent_api_key.setText(self._cfg.get("api_key", ""))
        self.cb_model.setEditText(self._cfg.get("model", "local-model"))
        self.sp_batch.setValue(int(self._cfg.get("batch_size", 20)))
        self.ent_context.setText(self._cfg.get("context", ""))
        self.chk_lite.setChecked(bool(self._cfg.get("lite", False)))
        self.ent_font.setText(self._cfg.get("custom_font", ""))
        self.sp_font_scale.setValue(float(self._cfg.get("font_scale", 1.0)))
        self.chk_auto_fit.setChecked(bool(self._cfg.get("auto_fit", True)))
        self.chk_strip_accents.setChecked(bool(self._cfg.get("strip_accents", False)))
        self.chk_debug_log.setChecked(bool(self._cfg.get("debug_log", False)))
        self._toggle_lite_mode()

    @staticmethod
    def _select_combo_data(cb: QComboBox, code: str) -> None:
        for i in range(cb.count()):
            if cb.itemData(i) == code:
                cb.setCurrentIndex(i)
                return

    # ------------------------------------------------------------------ #
    # UI Construction                                                     #
    # ------------------------------------------------------------------ #

    def _build_ui(self) -> None:
        wrapper = QWidget(self)
        wrapper.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        wrapper_layout = QVBoxLayout(wrapper)
        # Márgenes transparentes para que ChicaPulpo y borde.png sobresalgan sin recortarse
        wrapper_layout.setContentsMargins(150, 62, 76, 62)
        wrapper_layout.setSpacing(0)

        # Index 0 y 1: Fondo (bg.png) + Contenido
        bg_pm = _load_pixmap(_asset_path("bg.png"))
        self.sakura_root = SakuraCanvas(bg_pm, wrapper)
        root = self.sakura_root
        qss_resolved = (
            QSS.replace("__ARROW_UP__", ensure_png("chevron-up", 20, "#5B3896", 2.4))
            .replace("__ARROW_DOWN__", ensure_png("chevron-down", 20, "#5B3896", 2.4))
            .replace("__CHECK__", ensure_png("check", 12, "#FFFFFF", 3.4))
        )
        root.setStyleSheet(qss_resolved)
        wrapper_layout.addWidget(root)
        self.setCentralWidget(wrapper)

        outer = QVBoxLayout(root)
        outer.setContentsMargins(14, 10, 14, 14)
        outer.setSpacing(10)

        # --- Barra de título ---
        outer.addLayout(self._build_titlebar())

        # --- Cuerpo: Espacio reservado a la izquierda + Páginas a la derecha ---
        body = QHBoxLayout()
        body.setSpacing(12)

        spacer = QWidget()
        spacer.setFixedWidth(235)
        body.addWidget(spacer)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_main_page())
        self.stack.addWidget(self._build_settings_page())
        body.addWidget(self.stack, 1)

        outer.addLayout(body, 1)

        # Index 2: Borde (por encima del contenido y más grande que sakura_root)
        border_pm = _load_pixmap(_asset_path("borde.png"))
        self.border_overlay = BorderOverlay(border_pm, wrapper)
        self.border_overlay.raise_()

        # Index 3: Chica pulpo (por encima de todo)
        mascot_pm = _load_pixmap(_asset_path("ChicaPulpo.png"))
        self.char_panel = CharacterPanel(mascot_pm, wrapper)
        self.char_panel.raise_()

    def _build_titlebar(self) -> QHBoxLayout:
        bar = QHBoxLayout()
        bar.setContentsMargins(4, 2, 34, 2)
        bar.setSpacing(8)

        lbl_icon = QLabel()
        lbl_icon.setPixmap(self._app_icon_pm.scaled(26, 26, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        bar.addWidget(lbl_icon)

        lbl_title = QLabel("NatsukiCLI")
        lbl_title.setStyleSheet("font-size: 14px; font-weight: 800; color: #3D286B;")
        bar.addWidget(lbl_title)
        bar.addStretch(1)

        btn_min = QPushButton()
        set_btn_icon(btn_min, "minus", "#432B73", 14, hover="#6B46C1", stroke=2.4)
        btn_min.setObjectName("TitleBtn")
        btn_min.setFixedSize(26, 26)
        btn_min.clicked.connect(self.showMinimized)

        btn_close = QPushButton()
        set_btn_icon(btn_close, "x", "#432B73", 14, hover="#FFFFFF", stroke=2.4)
        btn_close.setObjectName("TitleCloseBtn")
        btn_close.setFixedSize(26, 26)
        btn_close.clicked.connect(self.close)

        bar.addWidget(btn_min)
        bar.addWidget(btn_close)
        return bar

    def _build_card_header(self, icon_txt: str, title: str, sparkle: bool = True) -> QHBoxLayout:
        h = QHBoxLayout()
        h.setSpacing(6)
        lbl = QLabel(label_html(EMOJI_MAP.get(icon_txt, icon_txt), title, "#5B3896", 15))
        lbl.setObjectName("CardTitle")
        h.addWidget(lbl)
        h.addStretch(1)
        if sparkle:
            sp = QLabel()
            sp.setPixmap(pixmap("sparkles", 16, "#9575FF"))
            sp.setObjectName("Sparkle")
            h.addWidget(sp)
        return h

    def _build_main_page(self) -> QWidget:
        page = QWidget()
        layout = QHBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        # --- Columna central: controles ---
        col_left = QVBoxLayout()
        col_left.setSpacing(10)

        # 1. JUEGO
        card_game = GlassCard()
        lg = QVBoxLayout(card_game)
        lg.setContentsMargins(14, 10, 14, 12)
        lg.setSpacing(6)
        lg.addLayout(self._build_card_header("🎮", "JUEGO"))
        self.game_stack = QStackedWidget()
        self.game_stack.setFixedHeight(38)

        game_input_w = QWidget()
        row_g = QHBoxLayout(game_input_w)
        row_g.setContentsMargins(0, 0, 0, 0)
        row_g.setSpacing(6)
        self.cb_game = QComboBox()
        self.cb_game.setEditable(True)
        self.cb_game.lineEdit().setPlaceholderText("Selecciona un juego...")
        self.cb_game.activated.connect(self._on_game_selected)
        row_g.addWidget(self.cb_game, 1)
        btn_g = QPushButton()
        set_btn_icon(btn_g, "folder-open", "#5B3896", 17)
        btn_g.setObjectName("IconButton")
        btn_g.setToolTip("Buscar carpeta del juego")
        btn_g.clicked.connect(self._browse_game)
        row_g.addWidget(btn_g)

        self.progress_bar = QProgressBar()
        self.progress_bar.setObjectName("GameProgress")
        self.progress_bar.setTextVisible(True)
        self.progress_bar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setFormat("Iniciando…")

        self.game_stack.addWidget(game_input_w)
        self.game_stack.addWidget(self.progress_bar)
        self.game_stack.setCurrentIndex(0)
        lg.addWidget(self.game_stack)
        col_left.addWidget(card_game)

        # 2. CSV
        card_csv = GlassCard()
        lc = QVBoxLayout(card_csv)
        lc.setContentsMargins(14, 10, 14, 12)
        lc.setSpacing(6)
        lc.addLayout(self._build_card_header("📄", "CSV (OPCIONAL)"))
        row_c = QHBoxLayout()
        row_c.setSpacing(6)
        self.ent_csv = QLineEdit()
        self.ent_csv.setPlaceholderText("Selecciona un archivo... (opcional)")
        row_c.addWidget(self.ent_csv, 1)
        btn_c = QPushButton()
        set_btn_icon(btn_c, "folder-open", "#5B3896", 17)
        btn_c.setObjectName("IconButton")
        btn_c.setToolTip("Seleccionar CSV")
        btn_c.clicked.connect(self._browse_csv)
        row_c.addWidget(btn_c)
        lc.addLayout(row_c)
        col_left.addWidget(card_csv)

        # 3. IDIOMAS (Origen + Destino)
        row_langs = QHBoxLayout()
        row_langs.setSpacing(10)

        card_src = GlassCard()
        ls = QVBoxLayout(card_src)
        ls.setContentsMargins(12, 10, 12, 12)
        ls.setSpacing(6)
        ls.addLayout(self._build_card_header("🌐", "ORIGEN", sparkle=False))
        self.cb_src = QComboBox()
        for label, code in LANG_OPTIONS_SRC:
            self.cb_src.addItem(label, code)
        ls.addWidget(self.cb_src)
        row_langs.addWidget(card_src, 1)

        card_tgt = GlassCard()
        lt = QVBoxLayout(card_tgt)
        lt.setContentsMargins(12, 10, 12, 12)
        lt.setSpacing(6)
        lt.addLayout(self._build_card_header("🌐", "DESTINO", sparkle=False))
        self.cb_tgt = QComboBox()
        for label, code in LANG_OPTIONS_TGT:
            self.cb_tgt.addItem(label, code)
        lt.addWidget(self.cb_tgt)
        row_langs.addWidget(card_tgt, 1)

        col_left.addLayout(row_langs)

        # 4. WORKERS + CONTEXTO
        row_wk_ctx = QHBoxLayout()
        row_wk_ctx.setSpacing(10)

        card_wk = GlassCard()
        lw = QVBoxLayout(card_wk)
        lw.setContentsMargins(14, 10, 14, 12)
        lw.setSpacing(6)
        lw.addLayout(self._build_card_header("👥", "WORKERS"))
        self.sp_workers = QSpinBox()
        self.sp_workers.setRange(1, 16)
        self.sp_workers.setFixedWidth(96)
        lw.addWidget(self.sp_workers)
        row_wk_ctx.addWidget(card_wk)

        card_ctx = GlassCard()
        lctx = QVBoxLayout(card_ctx)
        lctx.setContentsMargins(14, 10, 14, 12)
        lctx.setSpacing(6)
        lctx.addLayout(self._build_card_header("message-square-text", "CONTEXTO", sparkle=True))
        self.ent_context = QLineEdit()
        self.ent_context.setPlaceholderText("Novela visual de tono casual...")
        lctx.addWidget(self.ent_context)
        row_wk_ctx.addWidget(card_ctx, 1)

        col_left.addLayout(row_wk_ctx)

        # 5. CHECKBOXES OMITIR + MODO LITE
        card_opts = GlassCard()
        lo_row = QHBoxLayout(card_opts)
        lo_row.setContentsMargins(14, 11, 14, 11)
        lo_row.setSpacing(20)

        lo = QVBoxLayout()
        lo.setSpacing(7)
        self.chk_skip_extract = QCheckBox("OMITIR EXTRACCIÓN")
        self.chk_skip_translate = QCheckBox("OMITIR TRADUCCIÓN")
        self.chk_skip_install = QCheckBox("OMITIR INSTALACIÓN")
        lo.addWidget(self.chk_skip_extract)
        lo.addWidget(self.chk_skip_translate)
        lo.addWidget(self.chk_skip_install)
        lo_row.addLayout(lo)

        self.chk_lite = QCheckBox("MODO LITE")
        self.chk_lite.toggled.connect(self._toggle_lite_mode)
        lo_row.addWidget(self.chk_lite, 0, Qt.AlignmentFlag.AlignTop)
        lo_row.addStretch(1)
        col_left.addWidget(card_opts)

        col_left.addStretch(1)
        layout.addLayout(col_left, 46)

        # --- Columna derecha: LOG + PROCEDER / CONF ---
        col_right = QVBoxLayout()
        col_right.setSpacing(10)

        card_log = GlassCard(dark=True)
        ll = QVBoxLayout(card_log)
        ll.setContentsMargins(14, 10, 14, 12)
        ll.setSpacing(8)

        log_hdr = QHBoxLayout()
        lbl_log = QLabel(label_html("terminal", "LOG", "#5B3896", 15))
        lbl_log.setObjectName("CardTitle")
        log_hdr.addWidget(lbl_log)
        log_hdr.addStretch(1)
        ll.addLayout(log_hdr)

        self.txt_log = QPlainTextEdit()
        self.txt_log.setObjectName("LogBox")
        self.txt_log.setReadOnly(True)
        self.txt_log.setMaximumBlockCount(400)
        self.txt_log.setPlaceholderText("Listo para empezar. Selecciona una carpeta de juego y pulsa PROCEDER.")
        ll.addWidget(self.txt_log, 1)

        log_ftr = QHBoxLayout()
        self.chk_debug_log = QCheckBox("Depuración")
        self.chk_debug_log.setToolTip("Muestra todos los detalles técnicos en el log (modo depuración)")
        self.chk_debug_log.toggled.connect(self._on_debug_log_toggled)
        log_ftr.addWidget(self.chk_debug_log)
        log_ftr.addStretch(1)

        btn_clear = QPushButton("  Limpiar")
        set_btn_icon(btn_clear, "trash-2", "#4B327D", 15)
        btn_clear.setObjectName("GlassButton")
        btn_clear.setToolTip("Limpiar log")
        btn_clear.clicked.connect(self._clear_log)
        log_ftr.addWidget(btn_clear)
        ll.addLayout(log_ftr)

        col_right.addWidget(card_log, 1)

        # Botones inferiores
        row_actions = QHBoxLayout()
        row_actions.setSpacing(10)

        self.btn_run = QPushButton()
        self._set_run_state(False)
        self.btn_run.setObjectName("PinkButton")
        self.btn_run.setMinimumHeight(46)
        self.btn_run.clicked.connect(self._on_run_clicked)
        row_actions.addWidget(self.btn_run, 1)

        btn_conf = QPushButton("  Ajustes")
        set_btn_icon(btn_conf, "sliders-horizontal", "#4B327D", 18)
        btn_conf.setObjectName("GlassButton")
        btn_conf.setMinimumHeight(46)
        btn_conf.setMinimumWidth(110)
        btn_conf.clicked.connect(lambda: self.stack.setCurrentIndex(1))
        row_actions.addWidget(btn_conf)

        col_right.addLayout(row_actions)
        layout.addLayout(col_right, 54)
        return page

    def _build_settings_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        # Cabecera Configuración
        hdr_card = GlassCard()
        lh = QHBoxLayout(hdr_card)
        lh.setContentsMargins(16, 10, 16, 10)
        lh.setSpacing(10)

        lh_txt = QVBoxLayout()
        lh_txt.setSpacing(2)
        t_lbl = QLabel(label_html("sliders-horizontal", "Configuración", "#52328C", 20))
        t_lbl.setStyleSheet("font-size: 16px; font-weight: 800; color: #52328C;")
        s_lbl = QLabel("Ajusta la conexión, el contexto para el LLM y el comportamiento del mod.")
        s_lbl.setObjectName("HintLabel")
        lh_txt.addWidget(t_lbl)
        lh_txt.addWidget(s_lbl)
        lh.addLayout(lh_txt, 1)

        cat_badge = QLabel()
        cat_badge.setPixmap(self._app_icon_pm.scaled(32, 32, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        lh.addWidget(cat_badge)
        layout.addWidget(hdr_card)

        # Área desplazable con las secciones
        body_card = GlassCard()
        body_outer = QVBoxLayout(body_card)
        body_outer.setContentsMargins(6, 6, 6, 6)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        inner.setStyleSheet("background: transparent;")
        fl = QVBoxLayout(inner)
        fl.setContentsMargins(12, 10, 12, 10)
        fl.setSpacing(10)

        # --- Proveedor de API ---
        lbl_api = QLabel(label_html("cloud", "Proveedor de API", "#52328C", 16))
        lbl_api.setObjectName("SectionTitle")
        fl.addWidget(lbl_api)

        lbl_url = QLabel(label_html("link", "API Base URL", "#3B2B5C", 15))
        lbl_url.setObjectName("FieldLabel")
        fl.addWidget(lbl_url)

        row_url = QHBoxLayout()
        row_url.setSpacing(8)
        self.ent_lm_url = QLineEdit()
        row_url.addWidget(self.ent_lm_url, 1)
        self.btn_test_conn = QPushButton("  Probar conexión")
        set_btn_icon(self.btn_test_conn, "wifi", "#4B327D", 16)
        self.btn_test_conn.setObjectName("GlassButton")
        self.btn_test_conn.clicked.connect(self._test_connection)
        row_url.addWidget(self.btn_test_conn)
        fl.addLayout(row_url)

        self.lbl_conn_hint = QLabel("Usa la URL de OpenAI, LM Studio u otro proveedor compatible.")
        self.lbl_conn_hint.setObjectName("HintLabel")
        fl.addWidget(self.lbl_conn_hint)

        lbl_key = QLabel(label_html("key-round", "Clave de API (opcional)", "#3B2B5C", 15))
        lbl_key.setObjectName("FieldLabel")
        fl.addWidget(lbl_key)

        row_key = QHBoxLayout()
        row_key.setSpacing(6)
        self.ent_api_key = QLineEdit()
        self.ent_api_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.ent_api_key.setPlaceholderText("Déjala vacía si usas LM Studio local")
        row_key.addWidget(self.ent_api_key, 1)
        self.btn_eye = QPushButton()
        set_btn_icon(self.btn_eye, "eye", "#5B3896", 16)
        self.btn_eye.setObjectName("IconButton")
        self.btn_eye.setCheckable(True)
        self.btn_eye.toggled.connect(self._toggle_api_key_visibility)
        row_key.addWidget(self.btn_eye)
        fl.addLayout(row_key)

        # --- Modelos y Traducción ---
        lbl_mod = QLabel(label_html("package", "Modelos y Traducción", "#52328C", 16))
        lbl_mod.setObjectName("SectionTitle")
        fl.addWidget(lbl_mod)

        row_mod = QHBoxLayout()
        row_mod.setSpacing(8)
        self.cb_model = QComboBox()
        self.cb_model.setEditable(True)
        row_mod.addWidget(self.cb_model, 1)
        self.btn_detect = QPushButton("  Detectar modelos")
        set_btn_icon(self.btn_detect, "search", "#FFFFFF", 16)
        self.btn_detect.setObjectName("PinkButton")
        self.btn_detect.setStyleSheet("padding: 7px 14px; font-size: 12px;")
        self.btn_detect.clicked.connect(lambda: self._detect_models(silent=False))
        row_mod.addWidget(self.btn_detect)
        fl.addLayout(row_mod)

        row_batch = QHBoxLayout()
        row_batch.setSpacing(10)
        lbl_batch = QLabel(label_html("layers", "Tamaño de lote:", "#3B2B5C", 15))
        lbl_batch.setObjectName("FieldLabel")
        row_batch.addWidget(lbl_batch)
        self.sp_batch = QSpinBox()
        self.sp_batch.setRange(1, 200)
        self.sp_batch.setFixedWidth(90)
        row_batch.addWidget(self.sp_batch)
        lbl_bh = QLabel("Textos por petición al LLM.")
        lbl_bh.setObjectName("HintLabel")
        row_batch.addWidget(lbl_bh)
        row_batch.addStretch(1)
        fl.addLayout(row_batch)

        # --- Texto en el juego (Mod) ---
        lbl_mod_ui = QLabel(label_html("palette", "Texto en el juego (Mod)", "#52328C", 16))
        lbl_mod_ui.setObjectName("SectionTitle")
        fl.addWidget(lbl_mod_ui)

        row_font = QHBoxLayout()
        row_font.setSpacing(6)
        lbl_f = QLabel("Fuente:")
        lbl_f.setObjectName("FieldLabel")
        row_font.addWidget(lbl_f)
        self.ent_font = QLineEdit()
        self.ent_font.setPlaceholderText("Vacío = fuente original del juego")
        row_font.addWidget(self.ent_font, 1)
        btn_f = QPushButton("  Examinar .ttf…")
        set_btn_icon(btn_f, "folder-open", "#4B327D", 15)
        btn_f.setObjectName("GlassButton")
        btn_f.clicked.connect(self._browse_font)
        row_font.addWidget(btn_f)
        fl.addLayout(row_font)

        row_scale = QHBoxLayout()
        row_scale.setSpacing(12)
        lbl_sc = QLabel("Escala de fuente:")
        lbl_sc.setObjectName("FieldLabel")
        row_scale.addWidget(lbl_sc)
        self.sp_font_scale = QDoubleSpinBox()
        self.sp_font_scale.setRange(0.40, 2.50)
        self.sp_font_scale.setSingleStep(0.05)
        self.sp_font_scale.setDecimals(2)
        self.sp_font_scale.setFixedWidth(85)
        row_scale.addWidget(self.sp_font_scale)
        self.chk_auto_fit = QCheckBox("Auto-Fit al contenedor")
        row_scale.addWidget(self.chk_auto_fit)
        row_scale.addStretch(1)
        fl.addLayout(row_scale)

        self.chk_strip_accents = QCheckBox("Quitar tildes y signos ¿¡ (para fuentes sin acentos)")
        fl.addWidget(self.chk_strip_accents)

        banner = QFrame()
        banner.setObjectName("InfoBanner")
        bl = QHBoxLayout(banner)
        bl.setContentsMargins(10, 7, 10, 7)
        b_lbl = QLabel(label_html("info", "Si usas LM Studio, asegúrate de tenerlo ejecutándose en modo OpenAI-compatible.", "#6B5D8C", 14))
        b_lbl.setObjectName("HintLabel")
        bl.addWidget(b_lbl)
        fl.addWidget(banner)

        scroll.setWidget(inner)
        body_outer.addWidget(scroll)
        layout.addWidget(body_card, 1)

        # Barra inferior Configuración
        bot = QHBoxLayout()
        bot.setSpacing(10)

        btn_reset = QPushButton("  Restablecer")
        set_btn_icon(btn_reset, "rotate-ccw", "#4B327D", 16)
        btn_reset.setObjectName("GlassButton")
        btn_reset.setMinimumHeight(42)
        btn_reset.clicked.connect(self._reset_settings)
        bot.addWidget(btn_reset)

        bot.addStretch(1)

        btn_back = QPushButton("  Volver")
        set_btn_icon(btn_back, "arrow-left", "#4B327D", 16)
        btn_back.setObjectName("GlassButton")
        btn_back.setMinimumHeight(42)
        btn_back.clicked.connect(lambda: self.stack.setCurrentIndex(0))
        bot.addWidget(btn_back)

        btn_save = QPushButton("  Guardar cambios")
        set_btn_icon(btn_save, "check", "#FFFFFF", 16, stroke=2.6)
        btn_save.setObjectName("PinkButton")
        btn_save.setMinimumHeight(42)
        btn_save.clicked.connect(self._save_and_back)
        bot.addWidget(btn_save)

        layout.addLayout(bot)
        return page

    # ------------------------------------------------------------------ #
    # Window dragging & actions                                           #
    # ------------------------------------------------------------------ #

    def _sync_overlays(self) -> None:
        if hasattr(self, "border_overlay") and hasattr(self, "sakura_root"):
            g = self.sakura_root.geometry().adjusted(-75, -60, 80, 65)
            self.border_overlay.setGeometry(g)
            self.border_overlay.raise_()
        if hasattr(self, "char_panel") and hasattr(self, "sakura_root"):
            sr = self.sakura_root.geometry()
            top = max(0, sr.top() + 12)
            bot = min(self.height(), sr.bottom() + 14)
            self.char_panel.setGeometry(0, top, 460, max(100, bot - top))
            self.char_panel.raise_()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        QTimer.singleShot(0, self._sync_overlays)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._sync_overlays()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and 60 <= event.position().y() <= 112 and event.position().x() > 150:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._drag_pos is not None and event.buttons() & Qt.MouseButton.LeftButton:
            if not self.isMaximized():
                self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._drag_pos = None

    def _toggle_maximize(self) -> None:
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def _on_game_selected(self, index: int) -> None:
        folder = self.cb_game.itemText(index).strip()
        if folder:
            self.ent_csv.setText(str(Path(folder) / "static_translator.csv"))

    def _browse_game(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Selecciona la carpeta raíz del juego")
        if folder:
            self.cb_game.setEditText(folder)
            self.ent_csv.setText(str(Path(folder) / "static_translator.csv"))

    def _browse_csv(self) -> None:
        file, _ = QFileDialog.getSaveFileName(
            self,
            "Selecciona o crea el archivo CSV",
            self.ent_csv.text().strip() or "",
            "CSV (*.csv);;Todos (*.*)",
        )
        if file:
            self.ent_csv.setText(file)

    def _browse_font(self) -> None:
        file, _ = QFileDialog.getOpenFileName(
            self,
            "Selecciona una fuente (.ttf / .otf)",
            "",
            "Fuentes (*.ttf *.otf);;Todos (*.*)",
        )
        if file:
            self.ent_font.setText(file)

    def _toggle_api_key_visibility(self, checked: bool) -> None:
        set_btn_icon(self.btn_eye, "eye-off" if checked else "eye", "#5B3896", 16)
        self.ent_api_key.setEchoMode(
            QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
        )

    def _toggle_lite_mode(self) -> None:
        disabled = self.chk_lite.isChecked()
        for w in (self.ent_lm_url, self.ent_api_key, self.cb_model, self.btn_detect, self.btn_test_conn, self.ent_context):
            w.setEnabled(not disabled)

    def _reset_settings(self) -> None:
        for k in ("lm_url", "api_key", "model", "batch_size", "context", "lite", "custom_font", "font_scale", "auto_fit"):
            self._cfg[k] = DEFAULT_CONFIG[k]
        self._apply_config_to_ui()

    def _save_and_back(self) -> None:
        self._save_config()
        self.stack.setCurrentIndex(0)

    # ------------------------------------------------------------------ #
    # Network helpers (LM Studio / OpenAI-compatible)                     #
    # ------------------------------------------------------------------ #

    def _models_endpoint(self) -> str:
        url = self.ent_lm_url.text().strip() or DEFAULT_CONFIG["lm_url"]
        base = url.split("/v1/")[0] if "/v1/" in url else url.rstrip("/")
        if base.endswith("/v1"):
            return f"{base}/models"
        return f"{base}/v1/models"

    def _test_connection(self) -> None:
        self.lbl_conn_hint.setText("Probando conexión…")
        endpoint = self._models_endpoint()
        api_key = self.ent_api_key.text().strip()

        def worker():
            try:
                import requests

                headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
                r = requests.get(endpoint, headers=headers, timeout=4)
                r.raise_for_status()
                count = len(r.json().get("data", []))
                self._signals.conn_status.emit(True, f"Conexión OK ({count} modelo(s) disponible(s)).")
            except Exception as e:
                self._signals.conn_status.emit(False, f"No se pudo conectar: {e}")

        threading.Thread(target=worker, daemon=True).start()

    def _on_conn_status(self, ok: bool, msg: str) -> None:
        color = "#1F8A4C" if ok else "#C6284F"
        self.lbl_conn_hint.setStyleSheet(f"color: {color}; font-size: 11px; font-weight: 600;")
        self.lbl_conn_hint.setText(msg)

    def _detect_models(self, silent: bool) -> None:
        endpoint = self._models_endpoint()
        api_key = self.ent_api_key.text().strip()

        def worker():
            try:
                import requests

                headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
                r = requests.get(endpoint, headers=headers, timeout=3)
                r.raise_for_status()
                models = [m["id"] for m in r.json().get("data", []) if "id" in m]
                self._signals.models_found.emit(models, silent)
            except Exception as e:
                if not silent:
                    self._signals.conn_status.emit(False, f"Error al detectar modelos: {e}")

        threading.Thread(target=worker, daemon=True).start()

    def _on_models_found(self, models: list, silent: bool) -> None:
        if models:
            cur = self.cb_model.currentText().strip()
            self.cb_model.clear()
            for m in models:
                self.cb_model.addItem(m)
            if cur and cur in models:
                self.cb_model.setEditText(cur)
            else:
                self.cb_model.setCurrentIndex(0)
            self._append_log(f"[API] Modelos detectados: {', '.join(models)}\n")
        elif not silent:
            QMessageBox.information(self, "NatsukiCLI", "No se encontraron modelos cargados en el servidor.")

    # ------------------------------------------------------------------ #
    # Execution                                                           #
    # ------------------------------------------------------------------ #

    def _clear_log(self) -> None:
        self._raw_log_chunks.clear()
        self.txt_log.clear()

    def _on_debug_log_toggled(self, _checked: bool) -> None:
        self.txt_log.clear()
        for chunk in self._raw_log_chunks:
            rendered = self._format_log_chunk(chunk)
            if rendered:
                cursor = self.txt_log.textCursor()
                cursor.movePosition(cursor.MoveOperation.End)
                cursor.insertText(rendered)
                self.txt_log.setTextCursor(cursor)
        self.txt_log.ensureCursorVisible()

    @staticmethod
    def _format_user_line(line: str) -> str | None:
        """Convierte la salida del CLI en mensajes cortos y limpios que no salten de línea."""
        s = line.strip()
        if not s or "\x1b[" in s:
            return None

        # Pasos [1/4]..[4/4]
        if s.startswith("[1/4]"):
            return "– [1/4] Extracción omitida\n" if "omitida" in s.lower() else "▸ [1/4] Extrayendo textos…\n"
        if s.startswith("[2/4]"):
            if "omitida" in s.lower():
                return "– [2/4] Traducción omitida\n"
            return "▸ [2/4] Traduciendo (Lite)…\n" if "lite" in s.lower() else "▸ [2/4] Traduciendo (LLM)…\n"
        if s.startswith("[3/4]"):
            return "– [3/4] BepInEx omitido\n" if "omitida" in s.lower() else "▸ [3/4] Instalando BepInEx…\n"
        if s.startswith("[4/4]"):
            return "– [4/4] Mod omitido\n" if "omitida" in s.lower() else "▸ [4/4] Instalando mod…\n"

        # Resultados por paso
        m = re.search(r"(\d+)\s+textos nuevos", s)
        if m:
            return f"  ✔ {m.group(1)} textos nuevos\n"

        m = re.search(r"(\d+)\s+filas traducidas", s)
        if m:
            return f"  ✔ {m.group(1)} traducidas\n"

        if "BepInEx" in s and "listo" in s:
            return "  ✔ BepInEx listo\n"

        if s.startswith("✅ Instalado en"):
            return "  ✔ Mod instalado\n"

        if "¡Listo!" in s:
            return "\n✦ ¡Listo para jugar!\n"

        if s.startswith("[") and "] => [" in s:
            return f"{s}\n"

        if s.startswith(("✔", "✖", "[Error]", "[Cancelando")):
            return f"{s}\n"

        return None

    def _format_log_chunk(self, text: str) -> str:
        debug = self.chk_debug_log.isChecked()
        out_lines = []
        for ln in text.splitlines(keepends=True):
            s = ln.strip()
            if s in ("Error generating tree nodes:", "Sequence contains no matching element"):
                continue
            if debug:
                out_lines.append(ln)
            else:
                formatted = self._format_user_line(ln)
                if formatted:
                    out_lines.append(formatted)
        return "".join(out_lines)

    def _update_progress_from_chunk(self, text: str) -> None:
        if not self._running:
            return
        for ln in text.splitlines():
            s = ln.strip()
            if not s:
                continue
            if s.startswith("[1/4]") and "omitida" not in s.lower():
                self.progress_bar.setRange(0, 0)
                self.progress_bar.setFormat("Extrayendo textos…")
            elif s.startswith("[2/4]") and "omitida" not in s.lower():
                self.progress_bar.setRange(0, 0)
                self.progress_bar.setFormat("Traduciendo…")
            elif s.startswith("[3/4]") and "omitida" not in s.lower():
                self.progress_bar.setRange(0, 0)
                self.progress_bar.setFormat("Instalando BepInEx…")
            elif s.startswith("[4/4]") and "omitida" not in s.lower():
                self.progress_bar.setRange(0, 0)
                self.progress_bar.setFormat("Instalando mod…")
            else:
                m = re.search(r"Progreso:\s*(\d+)/(\d+)", s)
                if m:
                    cur, tot = int(m.group(1)), int(m.group(2))
                    pct = int(cur * 100 / tot) if tot else 0
                    self.progress_bar.setRange(0, max(1, tot))
                    self.progress_bar.setValue(min(cur, tot))
                    self.progress_bar.setFormat(f"Traduciendo… {cur}/{tot} ({pct}%)")

    def _append_log(self, text: str) -> None:
        self._raw_log_chunks.append(text)
        self._update_progress_from_chunk(text)
        filtered = self._format_log_chunk(text)
        if not filtered:
            return
        cursor = self.txt_log.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        cursor.insertText(filtered)
        self.txt_log.setTextCursor(cursor)
        self.txt_log.ensureCursorVisible()

    def _on_run_clicked(self) -> None:
        if self._running:
            self._cancel_process()
            return

        game_str = self.cb_game.currentText().strip()
        if not game_str or not Path(game_str).is_dir():
            QMessageBox.warning(self, "Carpeta inválida", "Selecciona una carpeta de juego válida.")
            return

        self._save_config()
        game_dir = Path(game_str)
        csv_str = self.ent_csv.text().strip()
        csv_path = Path(csv_str) if csv_str else (game_dir / "static_translator.csv")

        src_lang = self.cb_src.currentData() or self.cb_src.currentText().strip() or "en"
        tgt_lang = self.cb_tgt.currentData() or self.cb_tgt.currentText().strip() or "es"
        lm_url = self.ent_lm_url.text().strip() or DEFAULT_CONFIG["lm_url"]
        api_key = self.ent_api_key.text()
        model = self.cb_model.currentText().strip() or "local-model"
        batch_size = self.sp_batch.value()
        workers = self.sp_workers.value()
        custom_font = self.ent_font.text().strip()
        auto_fit = self.chk_auto_fit.isChecked()
        strip_accents = self.chk_strip_accents.isChecked()
        font_scale = round(self.sp_font_scale.value(), 2)
        lite = self.chk_lite.isChecked()
        context = self.ent_context.text().strip()
        skip_extract = self.chk_skip_extract.isChecked()
        skip_translate = self.chk_skip_translate.isChecked()
        skip_install = self.chk_skip_install.isChecked()

        self._running = True
        self._cancelled = False
        self.char_panel.set_beating(True)
        self._set_run_state(True)
        self.progress_bar.setRange(0, 0)
        self.progress_bar.setFormat("Iniciando…")
        self.game_stack.setCurrentIndex(1)
        self._clear_log()

        if getattr(sys, "frozen", False):
            from .auto_cmd import run_auto

            self._run_in_process(
                lambda: run_auto(
                    game_root=game_dir,
                    tgt_lang=tgt_lang,
                    src_lang=src_lang,
                    csv_path=csv_path,
                    model=model,
                    batch_size=batch_size,
                    workers=workers,
                    lm_url=lm_url,
                    custom_font=custom_font,
                    auto_fit=auto_fit,
                    font_scale=font_scale,
                    strip_accents=strip_accents,
                    lite=lite,
                    skip_extract=skip_extract,
                    skip_translate=skip_translate,
                    skip_install=skip_install,
                    context=context,
                    api_key=api_key,
                )
            )
        else:
            args = [
                "auto",
                str(game_dir),
                tgt_lang,
                src_lang,
                "--csv", str(csv_path),
                "--model", model,
                "--batch-size", str(batch_size),
                "--workers", str(workers),
                "--lm-url", lm_url,
                "--font-scale", str(font_scale),
            ]
            if custom_font:
                args.extend(["--custom-font", custom_font])
            if context:
                args.extend(["--context", context])
            args.append("--auto-fit" if auto_fit else "--no-auto-fit")
            if strip_accents:
                args.append("--strip-accents")
            if skip_extract:
                args.append("--skip-extract")
            if skip_translate:
                args.append("--skip-translate")
            if skip_install:
                args.append("--skip-install")
            if lite:
                args.append("--lite")
            self._run_cli_subprocess(args, api_key=api_key)

    def _run_in_process(self, fn) -> None:
        def worker():
            writer = _QueueWriter(self._signals)
            old_out, old_err = sys.stdout, sys.stderr
            sys.stdout = writer  # type: ignore[assignment]
            sys.stderr = writer  # type: ignore[assignment]
            try:
                fn()
                self._signals.finished.emit("Proceso completado.", True)
            except SystemExit as e:
                ok = e.code in (0, None)
                self._signals.finished.emit("Proceso completado." if ok else f"Finalizó con código {e.code}.", ok)
            except Exception as e:
                self._signals.append_text.emit(f"\n[Error] {e}\n")
                self._signals.finished.emit("Proceso con errores.", False)
            finally:
                sys.stdout = old_out
                sys.stderr = old_err

        threading.Thread(target=worker, daemon=True).start()

    def _run_cli_subprocess(self, args: list[str], api_key: str = "") -> None:
        cmd = [sys.executable, "-m", "static_translator", *args]
        self._signals.append_text.emit(f"$ {' '.join(cmd)}\n\n")

        def worker():
            try:
                env = os.environ.copy()
                env["PYTHONIOENCODING"] = "utf-8"
                env["PYTHONUTF8"] = "1"
                if api_key.strip():
                    env["OPENAI_API_KEY"] = api_key.strip()
                flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
                self._proc = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    bufsize=1,
                    env=env,
                    creationflags=flags,
                )
                assert self._proc.stdout is not None
                for line in self._proc.stdout:
                    self._signals.append_text.emit(line)
                rc = self._proc.wait()
                if self._cancelled:
                    self._signals.finished.emit("Cancelado por el usuario.", False)
                elif rc == 0:
                    self._signals.finished.emit("Proceso completado.", True)
                else:
                    self._signals.finished.emit(f"Finalizó con código {rc}.", False)
            except Exception as e:
                self._signals.append_text.emit(f"\n[Error] {e}\n")
                self._signals.finished.emit("Error al ejecutar.", False)
            finally:
                self._proc = None

        threading.Thread(target=worker, daemon=True).start()

    def _cancel_process(self) -> None:
        self._cancelled = True
        if self._proc is not None:
            try:
                self._proc.terminate()
            except Exception:
                pass
        self._append_log("\n[Cancelando proceso…]\n")

    def _on_process_finished(self, status: str, ok: bool) -> None:
        self._running = False
        self.char_panel.set_beating(False)
        self._set_run_state(False)
        self.game_stack.setCurrentIndex(0)
        self._append_log(f"\n{'✔' if ok else '✖'} {status}\n")

    def _set_run_state(self, running: bool) -> None:
        self.btn_run.setObjectName("CancelButton" if running else "PinkButton")
        self.btn_run.setStyle(self.btn_run.style())
        self.btn_run.setText("  CANCELAR" if running else "  PROCEDER")
        set_btn_icon(self.btn_run, "square" if running else "play", "#FFFFFF", 16)

    def closeEvent(self, event) -> None:  # noqa: N802
        self._save_config()
        if self._running and self._proc is not None:
            try:
                self._proc.terminate()
            except Exception:
                pass
        event.accept()


def run_gui() -> None:
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("NatsukiCLI.StaticTranslator")
        except Exception:
            pass
    app = QApplication.instance() or QApplication(sys.argv)
    win = StaticTranslatorWindow()
    app.setWindowIcon(win.windowIcon())
    win.show()
    app.exec()
