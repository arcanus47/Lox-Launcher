"""Tema y componentes visuales propios de Lox Launcher."""
from PySide6.QtCore import Qt, QTimer, QSize, QRect
from PySide6.QtGui import QColor, QPainter, QFont, QFontMetrics, QLinearGradient, QPainterPath
from PySide6.QtWidgets import QPushButton, QProgressBar, QWidget

TITLE, TEXT, LOGO = "Minercraftory", "Minecraftia", "Minecrafter"

QSS = """
* { font-family: 'Minecraftia'; font-size: 11px; color: #F6F0FF; }
#panel { background: rgba(17,11,27,232); border: 3px solid #07040C; border-top-color: #6D4E9C; }
QLabel#title { font-family: 'Minercraftory'; font-size: 24px; color: #D9BFFF; }
QPushButton#nav { font-family: 'Minercraftory'; font-size: 12px; background: transparent; border: none; border-bottom: 4px solid transparent; padding: 10px 3px; }
QPushButton#nav:hover { background: rgba(178,128,255,45); }
QPushButton#nav:checked { border-bottom-color: #B280FF; color: #D9BFFF; }
QPushButton#nav:focus { background: rgba(178,128,255,70); }
QLineEdit, QComboBox { background: #0A0710; border: 2px solid #4A3766; padding: 6px 10px; min-height: 30px; }
QLineEdit:focus, QComboBox:focus { border-color: #C79BFF; }
QComboBox QAbstractItemView, QListWidget { background: #0E0916; border: 2px solid #4A3766; selection-background-color: #6E46B0; outline: 0; }
QListWidget::item { padding: 9px; border-bottom: 1px solid #2A1F3B; }
QCheckBox::indicator { width: 14px; height: 14px; background: #0A0710; border: 2px solid #4A3766; }
QCheckBox::indicator:checked { background: #00C466; }
QSlider::groove:horizontal { height: 10px; background: #0A0710; border: 2px solid #4A3766; }
QSlider::sub-page:horizontal { background: #8F5FD6; }
QSlider::handle:horizontal { width: 14px; margin: -8px 0; background: #E3D0FF; border: 2px solid #07040C; }
QMessageBox, QDialog, QInputDialog { background: #171021; }
QPlainTextEdit#console { font-family: monospace; font-size: 12px; background: #07040C; border: 2px solid #4A3766; selection-background-color: #6E46B0; }
QTabWidget::pane { border: none; border-top: 2px solid #4A3766; }
QTabBar::tab { font-family: 'Minercraftory'; font-size: 12px; background: transparent; padding: 8px 9px; border-bottom: 4px solid transparent; }
QTabBar::tab:selected { color: #D9BFFF; border-bottom-color: #B280FF; }
QTabBar::tab:hover { background: rgba(178,128,255,45); }
"""

class BlockButton(QPushButton):
    """Botón con relieve de bloque; el principal tiene un destello animado."""
    def __init__(self, text, color="#4B3670", size=14, hero=False):
        super().__init__(text)
        self.color, self.hero, self.shine = QColor(color), hero, 0
        self.face = QFont(LOGO if hero else TITLE); self.face.setPixelSize(size)
        self.setAttribute(Qt.WA_Hover)
        if hero:
            timer = QTimer(self); timer.timeout.connect(self.tick); timer.start(33)

    def tick(self):
        self.shine = (self.shine + 7) % 800; self.update()

    def sizeHint(self):
        lines = self.text().split("\n"); m = QFontMetrics(self.face)
        return QSize(max(m.horizontalAdvance(t) for t in lines) + (90 if self.hero else 40), 72 if self.hero else 48)

    minimumSizeHint = sizeHint

    def paintEvent(self, e):
        p = QPainter(self); p.setFont(self.face)
        on = self.isEnabled(); down = 4 if self.isDown() or self.isChecked() else 0
        base = QColor(self.color if on else "#3A3444")
        if on and (self.underMouse() or self.isChecked()): base = base.lighter(125)
        r = self.rect()
        p.fillRect(r, QColor("#E3D0FF" if self.hasFocus() or self.isChecked() else "#07040C"))
        face = r.adjusted(3, 3 + down, -3, -3)
        p.fillRect(face, base.darker(180))
        top = face.adjusted(0, 0, 0, -(6 - down))
        p.fillRect(top, base.lighter(155)); p.fillRect(top.adjusted(3, 3, 0, 0), base)
        if self.hero and on and self.shine < r.width() + 60:
            p.save(); p.setClipRect(top); path = QPainterPath(); x = self.shine - 40
            path.moveTo(x, r.height()); path.lineTo(x + 30, 0); path.lineTo(x + 58, 0); path.lineTo(x + 28, r.height())
            p.fillPath(path, QColor(255, 255, 255, 60)); p.restore()
        p.setPen(QColor(0, 0, 0, 150)); p.drawText(top.translated(3, 3), Qt.AlignCenter, self.text())
        p.setPen(QColor("white" if on else "#948DA0")); p.drawText(top, Qt.AlignCenter, self.text())

class BlockBar(QProgressBar):
    """Barra de progreso por bloques, como una barra de experiencia."""
    def paintEvent(self, e):
        p = QPainter(self); n = 40; w = self.width() / n
        done = int(n * max(self.value(), 0) / self.maximum()) if self.maximum() else 0
        for i in range(n):
            p.fillRect(QRect(int(i * w), 0, int(w) - 2, self.height()), QColor("#3DF08F" if i < done else "#2A1F3B"))

class Wordmark(QWidget):
    """Logotipo gigante en 3D que se adapta al ancho disponible."""
    def __init__(self):
        super().__init__(); self.setMinimumHeight(190)

    def paintEvent(self, e):
        p = QPainter(self); f = QFont(LOGO); f.setPixelSize(100)
        wide = max(QFontMetrics(f).horizontalAdvance("LAUNCHER"), 1)
        f.setPixelSize(int(min(88, 100 * (self.width() * .62) / wide))); p.setFont(f)
        step = QFontMetrics(f).height()
        for i, word in enumerate(("LOX", "LAUNCHER")):
            y = 8 + step * i + QFontMetrics(f).ascent()
            p.setPen(QColor("#2B1150"))
            for d in range(8, 0, -1): p.drawText(4 + d, y + d, word)
            g = QLinearGradient(0, y - step, 0, y); g.setColorAt(0, QColor("white")); g.setColorAt(1, QColor("#BC8CFF"))
            p.setPen(g.stops()[0][1] if i == 0 else QColor("#C9A2FF")); p.drawText(4, y, word)
