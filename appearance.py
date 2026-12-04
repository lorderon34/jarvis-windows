"""Identidade visual e núcleo animado da central desktop."""
from collections import deque
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QIcon, QLinearGradient, QPainter, QPen, QPixmap, QPolygonF, QRadialGradient
from PySide6.QtWidgets import QWidget


STYLE = """
QWidget {background:#10151e; color:#e7edf6; font:10pt 'Segoe UI';}
QWidget#sidebar {background:#171e29; border-right:1px solid #2a3444;}
QWidget#sidebar QLabel, QWidget#sidebar QListWidget {background:transparent;}
QLabel#brand {color:#f4f6fc; font:700 17pt 'Segoe UI';}
QLabel#title {font:600 23pt 'Segoe UI'; color:#f3f6fc;}
QLabel#section {font:600 12pt 'Segoe UI';color:#e4ebf4;background:transparent;}
QLabel#hint, QLabel#note {color:#a2b1c6;background:transparent;}
QLabel#mark {color:#172c35;background:#87e1d4;border-radius:10px;font:700 15pt 'Segoe UI';}
QWidget#surface, QTextBrowser, QListWidget, QPlainTextEdit {background:#1a2230;border:1px solid #313d4f;border-radius:12px;}
QTextBrowser,QPlainTextEdit,QListWidget {padding:9px;selection-background-color:#36566c;}
QLabel#metric {background:#1a2230;border:1px solid #303d50;border-radius:10px;padding:9px 12px;}
QPushButton,QComboBox,QSpinBox,QLineEdit {background:#202a39;border:1px solid #37475e;border-radius:8px;padding:8px 11px;}
QLineEdit {background:#141d29;selection-background-color:#36566c;}
QPushButton:hover {background:#2b384a;border-color:#77918f;}
QPushButton:focus,QComboBox:focus,QSpinBox:focus,QLineEdit:focus,QListWidget:focus,QCheckBox:focus {border:1px solid #88dcd0;}
QPushButton:pressed {background:#334657;}
QPushButton:disabled {color:#78889f;}
QPushButton#accent {background:#91e4d3;color:#102b29;border:1px solid #a1f1e0;font-weight:600;}
QPushButton#accent:hover {background:#b2f2e7;}
QPushButton#accent:disabled {background:#394752;color:#b4c2cd;}
QPushButton#stop {color:#ffb5ad;background:#292028;border-color:#62434b;}
QPushButton#quiet {background:transparent;border:1px solid transparent;color:#adbed3;text-align:left;}
QPushButton#quiet:hover {background:#273243;color:#ffffff;}
QListWidget#nav {border:none;padding:0;outline:none;}
QListWidget::item {padding:7px;border-radius:6px;}
QListWidget#nav::item {padding:10px 8px;margin-bottom:3px;}
QListWidget#nav::item:hover {background:#222f40;}
QListWidget::item:selected {background:#2a424c;color:#b3f2e7;}
QCheckBox {spacing:8px;padding:4px;}
QScrollArea {border:none;}
QToolTip {background:#273449;color:white;border:1px solid #60728a;padding:5px;}
QTabWidget::pane {border:1px solid #344154;border-radius:8px;}
QTabBar::tab {padding:10px;background:#1c2633;color:#adbed3;}
QTabBar::tab:selected {color:#aff5e6;border-bottom:2px solid #91e4d3;}
"""


def glyph(code):
    pix = QPixmap(40,40)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setFont(QFont("Segoe Fluent Icons",20))
    p.setPen(QColor("#abd3d9"))
    p.drawText(pix.rect(),Qt.AlignmentFlag.AlignCenter,chr(code))
    p.end()
    return QIcon(pix)


class Reactor(QWidget):
    def __init__(self):
        super().__init__()
        self.samples = deque([0.]*64,maxlen=64)
        self.setFixedHeight(125)
        self.setAccessibleName("Núcleo do assistente e onda do microfone")
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update)

    def showEvent(self,event):
        self.timer.start(100)

    def hideEvent(self,event):
        self.timer.stop()

    def paintEvent(self,event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w,h = self.width(),self.height()
        bounds = QRectF(.5,.5,w-1,h-1)
        grad = QLinearGradient(0,0,w,h)
        for pos,color in [(0,"#1c3541"),(.55,"#192b3c"),(1,"#292b47")]:
            grad.setColorAt(pos,QColor(color))
        p.setBrush(grad)
        p.setPen(QColor("#344655"))
        p.drawRoundedRect(bounds,15,15)
        cx,cy = w*.78,h*.49
        for x in range(22,w-10,18):
            for y in range(14,h-8,18):
                p.setPen(QColor(130,198,203,33))
                p.drawPoint(x,y)
        p.save()
        p.translate(cx,cy)
        p.scale(1,.95)
        aura = QRadialGradient(0,0,82)
        aura.setColorAt(0,QColor(109,244,224,70))
        aura.setColorAt(1,QColor(85,173,204,0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(aura)
        p.drawEllipse(QPointF(),82,82)
        p.setBrush(Qt.BrushStyle.NoBrush)
        t = time.monotonic()*.23
        for ring in range(17):
            angle = ring*math.pi/16
            pts = QPolygonF()
            for j in range(67):
                phi = j*2*math.pi/66 + t
                rad = 42 + 3*math.sin(3*phi+2*angle+t)
                x = rad*math.sin(angle)*math.cos(phi)
                y = rad*math.cos(angle)
                z = rad*math.sin(angle)*math.sin(phi)
                pts.append(QPointF(x*.88-y*.47,x*.29+y*.55+z*.78))
            p.setPen(QPen(QColor.fromRgb(105+ring*6,228-ring*3,221+ring,175),1))
            p.drawPolyline(pts)
        p.rotate(-17)
        p.setPen(QPen(QColor(150,185,225,95),1))
        p.drawEllipse(QRectF(-86,-21,172,42))
        p.restore()
        p.setPen(QPen(QColor("#86ded0"),1.5))
        signal = QPolygonF()
        for i,amp in enumerate(self.samples):
            signal.append(QPointF(23+i*min(2.1,w/340),h-24+(-1 if i%2 else 1)*amp*14))
        p.drawPolyline(signal)
        p.end()
