"""Development-only raster fixture generator using the existing Qt runtime."""
from pathlib import Path
from PySide6.QtCore import QByteArray, Qt, QThread, Signal
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QFormLayout,QLabel,QComboBox,
    QSpinBox,QPushButton,QFileDialog,QMessageBox)
from .simulator import generate_batch, PROFILES, DIFFICULTIES


def render_png(svg, path):
    renderer=QSvgRenderer(QByteArray(svg))
    if not renderer.isValid(): raise ValueError('Invalid generated document')
    image=QImage(1700,2200,QImage.Format.Format_RGB32); image.fill(Qt.GlobalColor.white)
    painter=QPainter(image)
    try: renderer.render(painter)
    finally: painter.end()
    if not image.save(str(path),'PNG'): raise OSError('PNG write failed')


class GenerateWorker(QThread):
    completed=Signal(str); failed=Signal(str)
    def __init__(self,path,options,parent=None):
        super().__init__(parent); self.path=path; self.options=options
    def run(self):
        try: self.completed.emit(str(generate_batch(self.path,render=render_png,**self.options)))
        except Exception as exc: self.failed.emit(str(exc))


class SimulatorPanel(QWidget):
    def __init__(self):
        super().__init__(); self.worker=None
        layout=QVBoxLayout(self); label=QLabel('Generate fictional multi-profile raster COCs with independent mock records and hidden evaluator keys. No live data or automatic audit.'); label.setWordWrap(True); layout.addWidget(label)
        form=QFormLayout(); layout.addLayout(form)
        self.count=QSpinBox(); self.count.setRange(1,500); self.count.setValue(20); form.addRow('Work orders',self.count)
        self.seed=QSpinBox(); self.seed.setRange(0,2147483647); self.seed.setValue(42); form.addRow('Reproducible seed',self.seed)
        self.profile=QComboBox(); self.profile.addItems(['mixed',*PROFILES]); form.addRow('Profile',self.profile)
        self.difficulty=QComboBox(); self.difficulty.addItems(DIFFICULTIES); self.difficulty.setCurrentText('mixed'); form.addRow('Complexity',self.difficulty)
        self.generate=QPushButton('Generate raster document batch'); self.generate.clicked.connect(self.start); layout.addWidget(self.generate)
        self.status=QLabel('Choose a parent folder; a new batch subfolder will be created.'); self.status.setWordWrap(True); layout.addWidget(self.status); layout.addStretch()
    def start(self):
        if self.worker and self.worker.isRunning(): return
        parent=QFileDialog.getExistingDirectory(self,'Choose synthetic batch parent folder')
        if not parent:return
        from uuid import uuid4
        path=Path(parent)/('synthetic-'+uuid4().hex[:12]); opts=dict(count=self.count.value(),seed=self.seed.value(),profile=self.profile.currentText(),difficulty=self.difficulty.currentText())
        self.worker=GenerateWorker(path,opts,self); self.generate.setEnabled(False); self.status.setText('Generating fictional images…')
        self.worker.completed.connect(lambda p:self.status.setText('Batch created: '+p+'\nImport images from documents only. Keep evaluation_keys isolated.'))
        self.worker.failed.connect(lambda e:self.status.setText('Generation failed: '+e)); self.worker.finished.connect(lambda:self.generate.setEnabled(True)); self.worker.start()
