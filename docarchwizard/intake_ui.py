"""Event-driven Qt intake visualization; animation is not a substitute for results."""
from PySide6.QtCore import Qt, QThread, Signal, QVariantAnimation, QPointF, QRectF
from PySide6.QtGui import QPainter, QColor, QPen, QBrush, QLinearGradient, QPainterPath
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QProgressBar, QPlainTextEdit
from .intake import DEMO_BATCH, process_demo


class IntakeWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)

    def __init__(self, ledger, case, sequence, parent=None):
        super().__init__(parent)
        self.ledger, self.case, self.sequence = ledger, case, sequence

    def run(self):
        try:
            self.completed.emit(process_demo(self.ledger, self.case, self.sequence))
        except Exception as exc:
            self.failed.emit(str(exc))


class PipelineCanvas(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(235)
        self.position = None
        self.route = 'incoming'
        self.dark = False
        self.counts = (5, 0, 0)
        self.active = False

    def paintEvent(self, event):
        p = QPainter(self)
        try:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            w = self.width(); y = 75; left = 65; mid = w / 2; right = w - 65
            from .theme import appearance
            t=getattr(self,'theme_tokens',None) or appearance('Dark' if self.dark else 'Light')
            ink = QColor(t.ink)
            muted = QColor(t.muted)
            p.setPen(QPen(QColor(t.edge), 4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(left+45,y), QPointF(mid-60,y)); p.drawLine(QPointF(mid+60,y), QPointF(right-45,y))
            for x, name, count in ((left,'Awaiting QA/QC',self.counts[0]),(right,'Registered',self.counts[1])):
                folder = QPainterPath(); folder.moveTo(x-34,y+21); folder.lineTo(x-34,y-25); folder.lineTo(x-12,y-25); folder.lineTo(x-4,y-17); folder.lineTo(x+34,y-17); folder.lineTo(x+28,y+21); folder.closeSubpath()
                p.setPen(QPen(QColor('#926919'),2)); p.setBrush(QColor('#f4c665')); p.drawPath(folder)
                p.setPen(ink); p.drawText(QRectF(x-64,y+37,128,24),Qt.AlignmentFlag.AlignCenter,name)
                p.setPen(muted); p.drawText(QRectF(x-64,y+61,128,24),Qt.AlignmentFlag.AlignCenter,f'{count} documents')
            gradient = QLinearGradient(0,y-53,0,y+53); gradient.setColorAt(0,QColor(t.top)); gradient.setColorAt(1,QColor(t.bottom))
            p.setPen(QPen(QColor(t.accent if self.active else t.edge),2)); p.setBrush(QBrush(gradient)); p.drawRoundedRect(QRectF(mid-53,y-53,106,106),28,28)
            star=QPainterPath(); star.moveTo(mid,y-19); star.lineTo(mid+6,y-6); star.lineTo(mid+19,y); star.lineTo(mid+6,y+6); star.lineTo(mid,y+19); star.lineTo(mid-6,y+6); star.lineTo(mid-19,y); star.lineTo(mid-6,y-6); star.closeSubpath()
            p.setPen(QPen(QColor(t.accent),2)); p.setBrush(QColor(t.panel)); p.drawPath(star)
            p.setPen(ink); p.drawText(QRectF(mid-95,y+57,190,22),Qt.AlignmentFlag.AlignCenter,'QA/QC Agent')
            p.setPen(muted); p.drawText(QRectF(mid-230,y+81,460,22),Qt.AlignmentFlag.AlignCenter,getattr(self,'agent_status','Standard QA/QC • AI not configured'))
            p.setPen(muted); p.drawText(QRectF(mid-105,y+125,210,24),Qt.AlignmentFlag.AlignCenter,f'Needs review: {self.counts[2]}')
            if self.position is not None:
                progress=self.position
                if self.route=='incoming': x=left+(mid-left)*progress; yy=y
                elif self.route=='registered': x=mid+(right-mid)*progress; yy=y
                else: x=mid; yy=y+105*progress
                p.setPen(QPen(QColor(t.accent),2)); p.setBrush(QColor('#ffffff')); p.drawRoundedRect(QRectF(x-11,yy-15,22,30),3,3)
                p.drawLine(QPointF(x-6,yy-5),QPointF(x+6,yy-5)); p.drawLine(QPointF(x-6,yy+2),QPointF(x+6,yy+2))
        finally:
            p.end()


class IntakePanel(QWidget):
    audit_recorded = Signal()
    def __init__(self, ledger):
        super().__init__(); self.ledger=ledger; self.worker=None; self.busy=False; self.reduced=False
        self.index=0; self.registered=0; self.exceptions=0; self.pending_result=None; self.error=None
        layout=QVBoxLayout(self)
        title=QLabel('Document intake'); title.setObjectName('heading'); layout.addWidget(title)
        layout.addWidget(QLabel('Demonstration queue • no network scanner or live AI connected'))
        self.canvas=PipelineCanvas(); layout.addWidget(self.canvas)
        controls=QHBoxLayout(); controls.addStretch()
        self.pull=QPushButton('↓  Pull Files'); self.pull.setMinimumSize(170,54); self.pull.setStyleSheet('QPushButton {color:white;border:1px solid #326da4;border-radius:26px;background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #72abe0,stop:1 #326da4);font-weight:700;} QPushButton:disabled {background:#75899e;}'); self.pull.clicked.connect(self.start); controls.addWidget(self.pull); controls.addStretch(); layout.addLayout(controls)
        self.progress=QProgressBar(); self.progress.setRange(0,len(DEMO_BATCH)); self.progress.setValue(0); layout.addWidget(self.progress)
        self.status=QLabel('5 synthetic documents ready to retrieve'); self.status.setAlignment(Qt.AlignmentFlag.AlignCenter); layout.addWidget(self.status)
        self.review=QLabel('Needs Review: 0'); layout.addWidget(self.review)
        self.log=QPlainTextEdit(); self.log.setReadOnly(True); self.log.setMaximumBlockCount(100); layout.addWidget(self.log,1)
        self.animation=QVariantAnimation(self); self.animation.setStartValue(0.0); self.animation.setEndValue(1.0); self.animation.valueChanged.connect(self.move); self.animation.finished.connect(self.arrived)

    def configure(self,dark,reduced):
        self.canvas.dark=dark; self.reduced=reduced; self.canvas.update()

    def start(self):
        if self.busy: return
        self.busy=True; self.index=self.registered=self.exceptions=0; self.pull.setEnabled(False); self.log.clear(); self.progress.setValue(0); self.update_counts(); self.next_document()

    def update_counts(self):
        self.canvas.counts=(len(DEMO_BATCH)-self.index,self.registered,self.exceptions); self.canvas.update(); self.review.setText(f'Needs Review / errors: {self.exceptions}')

    def animate(self,route):
        self.canvas.route=route; self.canvas.position=0.0; self.canvas.update(); self.animation.setDuration(1 if self.reduced else 550); self.animation.start()

    def move(self,value):
        self.canvas.position=float(value); self.canvas.update()

    def next_document(self):
        if self.index==len(DEMO_BATCH):
            self.busy=False; self.pull.setEnabled(True); self.status.setText(f'Complete • {self.registered} registered • {self.exceptions} need review / errors'); return
        self.status.setText(f'Retrieving synthetic document {self.index+1} of {len(DEMO_BATCH)}'); self.animate('incoming')

    def arrived(self):
        self.canvas.position=None; self.canvas.update()
        if self.canvas.route=='incoming':
            self.status.setText('Preserving evidence and comparing against mock LIMS…'); self.canvas.active=True; self.canvas.update()
            self.pending_result=None; self.error=None
            self.worker=IntakeWorker(self.ledger,DEMO_BATCH[self.index],self.index+1,self)
            self.worker.completed.connect(self.receive); self.worker.failed.connect(self.fail); self.worker.finished.connect(self.worker_finished); self.worker.start()
        else:
            self.index+=1; self.progress.setValue(self.index); self.update_counts(); self.next_document()

    def receive(self,result): self.pending_result=result
    def fail(self,error): self.error=error

    def worker_finished(self):
        worker=self.worker; self.worker=None; worker.deleteLater(); self.canvas.active=False
        result=self.pending_result
        if result is not None:
            self.log.appendPlainText(f'{result.name} • audit #{result.audit_id} • {result.explanation}'); self.audit_recorded.emit()
        else: self.log.appendPlainText(f'Document {self.index+1}: processing failed: {self.error or "no result"}')
        if result is not None and result.registered:
            self.registered+=1; self.status.setText('Verified comparison → Registered'); self.animate('registered')
        else:
            self.exceptions+=1; self.status.setText('Exception → Needs Review'); self.animate('review')
