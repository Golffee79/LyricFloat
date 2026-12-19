"""LyricFloat desktop application. Start with python main.py --demo."""
import sys
import json
import hmac
import time
import argparse
from pathlib import Path
from PyQt6.QtCore import Qt, QTimer, QSettings, QRectF, QPoint
from PyQt6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen, QIcon, QPixmap
from PyQt6.QtNetwork import QHostAddress
from PyQt6.QtWebSockets import QWebSocketServer
from PyQt6.QtWidgets import (QApplication, QWidget, QLabel, QVBoxLayout, QHBoxLayout, QFormLayout,
    QPushButton, QComboBox, QSpinBox, QCheckBox, QColorDialog, QFontComboBox, QSystemTrayIcon, QMenu, QMessageBox)
from core import Timeline
from config import PORT, bridge_token

DEMO = [{'start': t, 'text': s} for t,s in [(0,'♪'),(1500,'Underneath the city lights'),(5500,'Every moment feels brand new'),(9500,'We can watch the skyline glow'),(13500,'Chasing echoes through the night'),(17500,'♪')]]
DEFAULTS = dict(style='Three lines', font='Sans Serif', size=34, color='#ffffff', highlight='#72e6a8', background=35, outline=3, width=75, offset=0, position='Bottom', monitor=0, hide_pause=True, click=True, enabled=True, show_track=True)

class Bridge:
    def __init__(self, timeline):
        self.timeline = timeline
        self.token = bridge_token()
        self.server = QWebSocketServer('LyricFloat', QWebSocketServer.SslMode.NonSecureMode)
        self.clients = set()
        self.active = None
        self.last_message = 0.0
        self.last_refresh = 0.0
        self.unavailable_since = 0.0
        self.connection_status = ''
        self.ok = self.server.listen(QHostAddress(QHostAddress.SpecialAddress.LocalHost), PORT)
        self.server.newConnection.connect(self.accept)
        self.watchdog = QTimer(self.server)
        self.watchdog.timeout.connect(self.check_connection)
        self.watchdog.start(500)
    def check_connection(self):
        if self.active is None:
            return
        now = time.monotonic()
        age = now - self.last_message
        if age > 10:
            self.connection_status = 'Reconnecting to Spotify'
            sock = self.active
            self.active = None
            self.timeline.received = 0
            self.unavailable_since = 0.0
            sock.abort()
        elif age > 1.2 or (self.timeline.needs_lines and now - self.last_refresh >= 1.0):
            self.last_refresh = now
            self.active.sendTextMessage('{"type":"refresh"}')
    def accept(self):
        while self.server.hasPendingConnections():
            sock = self.server.nextPendingConnection()
            if len(self.clients) >= 4:
                sock.close(); sock.deleteLater(); continue
            self.clients.add(sock)
            sock.setMaxAllowedIncomingMessageSize(1024*1024)
            sock.textMessageReceived.connect(lambda msg, s=sock: self.message(s,msg))
            sock.disconnected.connect(lambda s=sock: self.disconnected(s))
            QTimer.singleShot(2500, lambda s=sock: self.expire(s))
    def expire(self,s):
        if s in self.clients and s is not self.active: s.close()
    def disconnected(self,s):
        self.clients.discard(s)
        if self.active is s:
            self.active = None
            self.timeline.received = 0
            self.unavailable_since = 0.0
            self.connection_status = 'Reconnecting to Spotify'
        s.deleteLater()
    def message(self,s,raw):
        if len(raw)>1024*1024: s.close(); return
        try: m=json.loads(raw)
        except (ValueError, RecursionError): s.close(); return
        if not isinstance(m,dict): s.close(); return
        now = time.monotonic()
        if s is not self.active:
            token = m.get('token')
            if m.get('type')!='auth' or not isinstance(token,str) or not token.isascii() or not hmac.compare_digest(token,self.token):
                s.close(); return
            old=self.active
            self.active=s
            self.last_message=now
            self.last_refresh=0.0
            self.unavailable_since=0.0
            self.connection_status='Connected — waiting for playback'
            self.timeline.received=0
            if old is not None: old.close()
            return
        if m.get('type') == 'heartbeat':
            self.last_message = now
            self.connection_status = 'Spotify player temporarily unavailable'
            if self.unavailable_since == 0.0:
                self.unavailable_since = now
            if self.timeline.received <= 0 or now - self.unavailable_since >= 2.0:
                self.timeline.received = 0
        elif self.timeline.ingest(m, now):
            self.last_message = now
            self.unavailable_since = 0.0
            self.connection_status = ''
            if self.timeline.needs_lines and now - self.last_refresh >= 1.0:
                self.last_refresh = now
                s.sendTextMessage('{"type":"refresh"}')

class Overlay(QWidget):
    def __init__(self, studio):
        super().__init__()
        self.studio=studio; self.cfg=studio.cfg; self.frame_data=('', '', '', 0.0); self.track_info=('', ''); self.status_hint=''; self.drag=None
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle('LyricFloat Overlay')
        self.flags()
    def flags(self):
        flags=Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus
        if self.cfg['click']: flags |= Qt.WindowType.WindowTransparentForInput
        self.setWindowFlags(flags)
    def place(self):
        screens=QApplication.screens()
        g=screens[min(max(0,self.cfg['monitor']),len(screens)-1)].availableGeometry()
        w=min(g.width(),max(220,int(g.width()*self.cfg['width']/100)))
        h=min(g.height(),max(100,int(self.cfg['size']*4.5+38)) + (48 if self.cfg['show_track'] else 0))
        self.resize(w,h)
        x=g.x()+(g.width()-w)//2
        y={'Top':g.y()+15,'Center':g.y()+(g.height()-h)//2,'Bottom':g.y()+g.height()-h-15}.get(self.cfg['position'],g.y())
        if self.cfg['position']=='Custom':
            x=self.cfg.get('x',x); y=self.cfg.get('y',g.y()+g.height()-h-15)
            x=max(g.left(),min(x,g.right()-w+1)); y=max(g.top(),min(y,g.bottom()-h+1))
        self.move(x,y)
    def mousePressEvent(self,e):
        if e.button()==Qt.MouseButton.LeftButton and not self.cfg['click']:
            self.drag=e.globalPosition().toPoint()-self.pos()
    def mouseMoveEvent(self,e):
        if self.drag is not None: self.move(e.globalPosition().toPoint()-self.drag)
    def mouseReleaseEvent(self,e):
        if self.drag is not None:
            self.drag=None; self.cfg.update(position='Custom',x=self.x(),y=self.y()); self.studio.position.setCurrentText('Custom'); self.studio.save()
    def draw_line(self,p,text,center_y,size,color,outline=None):
        if not text: return
        font=QFont(self.cfg['font']); font.setPixelSize(size); font.setWeight(QFont.Weight.DemiBold)
        fm=QFontMetricsF(font)
        # Shrink long lines to fit, preserving complex-script shaping in Qt.
        usable=self.width()-40
        while fm.horizontalAdvance(text)>usable and font.pixelSize()>12:
            font.setPixelSize(max(12,int(font.pixelSize()*0.9))); fm=QFontMetricsF(font)
        if fm.horizontalAdvance(text)>usable:
            text=fm.elidedText(text,Qt.TextElideMode.ElideRight,int(usable))
        path=QPainterPath(); path.addText(0,0,font,text)
        b=path.boundingRect(); path.translate((self.width()-b.width())/2-b.x(),center_y-b.height()/2-b.y())
        b=path.boundingRect()
        stroke = self.cfg['outline'] if outline is None else outline
        if stroke:
            pen=QPen(QColor(0,0,0,230),float(stroke)*2); pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin); p.strokePath(path,pen)
        p.fillPath(path,QColor(color))
    def paintEvent(self,e):
        p=QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing); p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        prev,cur,nxt,_=self.frame_data; c=self.cfg; size=c['size']; mid=self.height()/2
        title, artist = self.track_info if c['show_track'] else ('', '')
        if not (prev or cur or nxt or title or artist or self.status_hint) and c['click']: return
        if c['background'] or not c['click']:
            p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(9,12,17,max(35 if not c['click'] else 0,int(c['background']*2.55))))
            p.drawRoundedRect(QRectF(4,4,self.width()-8,self.height()-8),15,15)
        if c['show_track']:
            self.draw_line(p,title,17,15,c['color'],outline=min(1,c['outline']))
            self.draw_line(p,artist,36,12,'#b9c0cc',outline=min(1,c['outline']))
            mid += 24
        if c['style'] in ('Three lines', 'Three lines highlight'):
            self.draw_line(p,prev,mid-size*1.25,max(12,int(size*.65)),'#a2a6b0')
            self.draw_line(p,nxt,mid+size*1.25,max(12,int(size*.65)),'#a2a6b0')
        self.draw_line(p,cur,mid,size,c['highlight'] if c['style'] in ('Line highlight', 'Three lines highlight') else c['color'])
        if not cur and self.status_hint:
            self.draw_line(p,self.status_hint,mid,max(12,int(size*.52)),'#9aa3b2',outline=min(1,c['outline']))

class Studio(QWidget):
    def __init__(self,demo=False):
        super().__init__(); self.setWindowTitle('LyricFloat / Studio'); self.resize(490,650)
        self.settings=QSettings('LyricFloat','Studio'); self.cfg={}
        for k,v in DEFAULTS.items(): self.cfg[k]=self.settings.value(k,v,type=type(v))
        if self.cfg['style'] not in ('Minimal subtitle', 'Line highlight', 'Three lines', 'Three lines highlight'):
            self.cfg['style'] = 'Three lines'
        for k in ('x','y'):
            if self.settings.contains(k): self.cfg[k]=self.settings.value(k,type=int)
        self.timeline=Timeline(); self.demo=demo; self.demo_start=time.monotonic(); self.bridge=Bridge(self.timeline)
        self.overlay=Overlay(self)
        self.build(); self.overlay.place(); self.tray=None
        if QSystemTrayIcon.isSystemTrayAvailable():
            pix=QPixmap(64,64); pix.fill(QColor('#17251e')); p=QPainter(pix); p.setPen(QColor('#72e6a8')); f=QFont('Sans Serif',36); p.setFont(f); p.drawText(pix.rect(),Qt.AlignmentFlag.AlignCenter,'♪'); p.end()
            self.tray=QSystemTrayIcon(QIcon(pix),self); menu=QMenu(self); menu.addAction('Open Studio',self.show); menu.addAction('Toggle overlay',lambda:self.enabled.setChecked(not self.enabled.isChecked())); menu.addAction('Unlock / lock overlay',lambda:self.click.setChecked(not self.click.isChecked())); menu.addAction('Quit',QApplication.instance().quit); self.tray.setContextMenu(menu); self.tray.activated.connect(lambda r:self.show() if r==QSystemTrayIcon.ActivationReason.Trigger else None); self.tray.show()
        self.timer=QTimer(self); self.timer.setTimerType(Qt.TimerType.PreciseTimer); self.timer.timeout.connect(self.tick); self.timer.start(16)
        QApplication.instance().screenAdded.connect(lambda _:self.refresh_screens()); QApplication.instance().screenRemoved.connect(lambda _:self.refresh_screens())
    def build(self):
        layout=QVBoxLayout(self); layout.setContentsMargins(24,20,24,20); layout.setSpacing(14)
        title=QLabel('LyricFloat'); title.setObjectName('title'); layout.addWidget(title)
        subtitle=QLabel('DESKTOP LYRICS  /  STUDIO'); subtitle.setObjectName('muted'); layout.addWidget(subtitle)
        self.status=QLabel('Waiting for Spotify'); self.status.setWordWrap(True); self.status.setObjectName('status'); layout.addWidget(self.status)
        form=QFormLayout(); form.setSpacing(10); layout.addLayout(form)
        def combo(k,items,label):
            w=QComboBox(); w.addItems(items); w.setCurrentText(self.cfg[k]); w.currentTextChanged.connect(lambda v:self.change(k,v)); form.addRow(label,w); return w
        def spin(k,lo,hi,label,suffix=''):
            w = QSpinBox()
            w.setRange(lo, hi)
            w.setValue(self.cfg[k])
            w.setSuffix(suffix)
            w.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
            w.setToolTip('Type a value or use the arrow keys to adjust')
            w.valueChanged.connect(lambda v: self.change(k, v))
            form.addRow(label, w)
            return w
        def check(k,label):
            w=QCheckBox(label); w.setChecked(self.cfg[k]); w.toggled.connect(lambda v:self.change(k,v)); return w
        self.style=combo('style',['Minimal subtitle','Line highlight','Three lines','Three lines highlight'],'Style')
        font=QFontComboBox(); font.setCurrentFont(QFont(self.cfg['font'])); font.currentFontChanged.connect(lambda v:self.change('font',v.family())); form.addRow('Typeface',font)
        spin('size',16,80,'Text size',' px'); spin('outline',0,8,'Text outline',' px'); spin('background',0,100,'Background opacity',' %'); spin('width',25,100,'Overlay width',' %')
        color_row = QWidget(self)
        color_row.setMinimumHeight(36)
        colors = QHBoxLayout(color_row)
        colors.setContentsMargins(0, 0, 0, 0)
        colors.setSpacing(10)
        self.color_buttons = {}
        for key, label in [('color', 'Text'), ('highlight', 'Highlight')]:
            b = QPushButton(label, color_row)
            b.setCursor(Qt.CursorShape.ArrowCursor)
            b.clicked.connect(lambda _, k=key, btn=b: self.pick(k, btn))
            self.color_button(b, key)
            self.color_buttons[key] = b
            colors.addWidget(b, 1)
        form.addRow('Colors', color_row)
        self.position=combo('position',['Bottom','Center','Top','Custom'],'Position')
        self.monitor=QComboBox(); self.monitor.addItems([f'{i+1} · {s.name()}' for i,s in enumerate(QApplication.screens())]); self.monitor.setCurrentIndex(min(self.cfg['monitor'],self.monitor.count()-1)); self.monitor.currentIndexChanged.connect(lambda v:self.change('monitor',max(0,v))); form.addRow('Display',self.monitor)
        self.offset_spin=spin('offset',-5000,5000,'Sync offset (+ earlier)',' ms')
        self.offset_spin.setSingleStep(50)
        self.enabled=check('enabled','Show overlay'); self.click=check('click','Click-through (lock position)'); pause=check('hide_pause','Hide when paused')
        self.show_track=check('show_track','Show song title and artist')
        for w in (self.enabled,self.click,pause,self.show_track): layout.addWidget(w)
        row=QHBoxLayout(); self.demo_btn=QPushButton('Stop demo' if self.demo else 'Try demo'); self.demo_btn.clicked.connect(self.toggle_demo); row.addWidget(self.demo_btn)
        quit_btn=QPushButton('Quit'); quit_btn.clicked.connect(QApplication.instance().quit); row.addWidget(quit_btn); layout.addLayout(row)
        note=QLabel('Lyrics use Spotify line timestamps. Use negative offset if lyrics appear early, positive if late. Unlock click-through to drag.'); note.setWordWrap(True); note.setObjectName('muted'); layout.addWidget(note); layout.addStretch()
    def refresh_screens(self):
        self.monitor.blockSignals(True); self.monitor.clear(); self.monitor.addItems([f'{i+1} · {s.name()}' for i,s in enumerate(QApplication.screens())]); self.cfg['monitor']=min(self.cfg['monitor'],max(0,self.monitor.count()-1)); self.monitor.setCurrentIndex(self.cfg['monitor']); self.monitor.blockSignals(False); self.overlay.place()
    def color_button(self,b,k):
        color = QColor(self.cfg[k])
        pix = QPixmap(18, 18)
        pix.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pix)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor('#697382'), 1))
        painter.setBrush(color)
        painter.drawRoundedRect(QRectF(1, 1, 16, 16), 4, 4)
        painter.end()
        b.setIcon(QIcon(pix))
        b.setIconSize(pix.size())
        label = 'Text' if k == 'color' else 'Highlight'
        b.setText(label)
        b.setToolTip(f'{label} color: {color.name().upper()} — click to change')
        b.setAccessibleName(f'{label} color {color.name().upper()}')
    def pick(self,k,b):
        color=QColorDialog.getColor(QColor(self.cfg[k]),self)
        if color.isValid(): self.change(k,color.name()); self.color_button(b,k)
    def change(self,k,v):
        self.cfg[k]=v; self.save()
        if k=='click': self.overlay.flags()
        if k in ('position','monitor','width','size','click','show_track'): self.overlay.place()
        self.overlay.update()
    def save(self):
        for k,v in self.cfg.items(): self.settings.setValue(k,v)
    def toggle_demo(self):
        self.demo=not self.demo; self.demo_start=time.monotonic(); self.demo_btn.setText('Stop demo' if self.demo else 'Try demo')
    def tick(self):
        now=time.monotonic()
        if self.demo:
            pos=int((now-self.demo_start)*1000)%21000
            t=Timeline(); t.ingest(dict(type='state',track='demo',title='Original demo text',artist='LyricFloat Demo',version=1,position=pos,duration=21000,playing=True,status='Demo mode',lines=DEMO),now)
        else: t=self.timeline
        fresh=self.demo or (self.bridge.active is not None and t.fresh(now, ttl=4.0))
        if fresh:
            state = t.status
        elif not self.bridge.ok:
            state = f'Port {PORT} unavailable — close other LyricFloat instances'
        elif self.bridge.active is not None:
            state = self.bridge.connection_status or 'Spotify connected — recovering playback data'
        else:
            state = self.bridge.connection_status or 'Waiting for Spotify extension'
        info=(t.title,t.artist) if fresh else ('','')
        label=state+('\n'+' · '.join(x for x in info if x) if any(info) else '')
        if self.status.text()!=label: self.status.setText(label)
        data=t.frame(self.cfg['offset'],now) if fresh else ('','','',0.0)
        status_hint=(t.status or 'No synced lyrics on Spotify') if (fresh and t.track and not t.lines) else ''
        show=self.cfg['enabled'] and (not self.cfg['click'] or (fresh and bool(data[1] or (data[2] and self.cfg['style'] not in ('Minimal subtitle','Line highlight')) or (self.cfg['show_track'] and any(info)) or status_hint) and (t.playing or not self.cfg['hide_pause'])))
        if show:
            if not self.overlay.isVisible(): self.overlay.show()
            if data!=self.overlay.frame_data or info!=self.overlay.track_info or status_hint!=self.overlay.status_hint:
                self.overlay.frame_data=data; self.overlay.track_info=info; self.overlay.status_hint=status_hint; self.overlay.update()
        elif self.overlay.isVisible(): self.overlay.hide()
    def closeEvent(self,e):
        self.save()
        if self.tray: self.hide(); e.ignore()
        else: QApplication.instance().quit(); e.accept()

ASSET_DIR = Path(__file__).resolve().parent / 'assets'
STYLE = '''
QWidget { background: #14171d; color: #e7eaf0; font-size: 13px; }
QLabel#title { font-size: 30px; font-weight: 700; color: #80e7ae; }
QLabel#muted { color: #a0a8b5; font-size: 11px; }
QLabel#status {
    padding: 12px; background: #202a26; color: #9be5b8; border-radius: 8px;
}
QPushButton, QComboBox, QSpinBox {
    background: #232832; border: 1px solid #383f4a;
    border-radius: 7px; padding: 6px 10px; min-height: 22px;
}
QPushButton:hover, QComboBox:hover, QSpinBox:hover {
    background: #2b323d; border-color: #505c6b;
}
QPushButton:focus, QComboBox:focus, QSpinBox:focus {
    border-color: #72e6a8;
}
QPushButton:pressed { background: #1b2028; }
QComboBox { padding-right: 32px; }
QComboBox::drop-down {
    subcontrol-origin: padding; subcontrol-position: center right;
    width: 30px; border: none; background: transparent;
}
QComboBox::down-arrow {
    image: url("@ASSETS@/chevron-down.svg"); width: 14px; height: 14px;
}
QComboBox QAbstractItemView {
    background: #20252e; color: #e7eaf0;
    border: 1px solid #424c59; border-radius: 7px; padding: 4px;
    selection-background-color: #30463d; selection-color: #c3f6d9;
    outline: 0;
}
QComboBox QAbstractItemView::item { min-height: 28px; padding: 3px 8px; }
QComboBox QLineEdit, QSpinBox QLineEdit {
    background: transparent; border: none; padding: 0;
    selection-background-color: #37644e; selection-color: #ffffff;
}
QCheckBox { spacing: 10px; min-height: 22px; }
QCheckBox::indicator {
    width: 18px; height: 18px; border: 1px solid #505c6b;
    border-radius: 5px; background: #232832;
}
QCheckBox::indicator:hover, QCheckBox::indicator:focus { border-color: #72e6a8; }
QCheckBox::indicator:checked {
    background: #72e6a8; border-color: #72e6a8;
    image: url("@ASSETS@/check.svg");
}
QCheckBox::indicator:checked:hover { background: #9bf1bc; }
'''.replace('@ASSETS@', ASSET_DIR.as_posix())

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--demo',action='store_true')
    ap.add_argument('--minimized',action='store_true')
    args=ap.parse_args()
    app=QApplication(sys.argv[:1]); app.setQuitOnLastWindowClosed(False)
    studio=Studio(args.demo); studio.setStyleSheet(STYLE)
    if not args.minimized or studio.tray is None:
        studio.show()
    sys.exit(app.exec())
if __name__=='__main__': main()
