"""Review-only scanning workspace. No automatic approval or reference edits."""
import json
from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QLineEdit,QFileDialog,QPlainTextEdit)
from .document_scan import scan

class ScanWorker(QThread):
    done=Signal(object); failed=Signal(str)
    def __init__(self,ledger,path,exe,parent):
        super().__init__(parent); self.ledger=ledger; self.path=path; self.exe=exe
    def run(self):
        try: self.done.emit(scan(self.ledger,self.path,self.exe or None))
        except Exception as exc: self.failed.emit(str(exc))

class DocumentScanPanel(QWidget):
    def __init__(self,ledger):
        super().__init__(); self.ledger=ledger; self.worker=None; self.result=None
        layout=QVBoxLayout(self)
        label=QLabel('Local OCR review. Original bytes are preserved. Extracted text is not approved and never writes to LIMS.'); label.setWordWrap(True); layout.addWidget(label)
        row=QHBoxLayout(); self.exe=QLineEdit(); self.exe.setPlaceholderText('Tesseract executable (optional if on PATH)'); row.addWidget(self.exe)
        browse=QPushButton('Browse…'); browse.clicked.connect(self.browse); row.addWidget(browse); layout.addLayout(row)
        self.start_button=QPushButton('Scan PDF or image'); self.start_button.clicked.connect(self.start); layout.addWidget(self.start_button)
        self.status=QLabel('Ready'); self.status.setWordWrap(True); layout.addWidget(self.status)
        self.output=QPlainTextEdit(); self.output.setReadOnly(True); layout.addWidget(self.output,1)
        self.export_button=QPushButton('Export unverified extraction JSON'); self.export_button.setEnabled(False); self.export_button.clicked.connect(self.export); layout.addWidget(self.export_button)
    def browse(self):
        path,_=QFileDialog.getOpenFileName(self,'Select trusted Tesseract executable')
        if path: self.exe.setText(path)
    def start(self):
        if self.worker and self.worker.isRunning(): return
        path,_=QFileDialog.getOpenFileName(self,'Select original COC','','Documents (*.pdf *.png *.jpg *.jpeg)')
        if not path:return
        self.result=None; self.output.clear(); self.export_button.setEnabled(False); self.start_button.setEnabled(False); self.status.setText('Scanning locally…')
        self.worker=ScanWorker(self.ledger,path,self.exe.text().strip(),self); self.worker.done.connect(self.show_result); self.worker.failed.connect(self.status.setText); self.worker.finished.connect(lambda:self.start_button.setEnabled(True)); self.worker.start()
    def show_result(self,result):
        self.result=result; self.status.setText('Scan complete — human verification required. SHA-256: '+result['digest']); self.export_button.setEnabled(True)
        lines=[]
        for page in result['pages']:
            lines.append(f"Page {page['page']} — {page['profile'] or 'Unknown layout'}")
            for key,field in page['fields'].items(): lines.append(f"{key}: {field['value'] or '[unread/blank]'} (OCR score {field['confidence']})")
            for i,row in enumerate(page['samples'],1):
                lines.append('Sample row '+str(i)+': '+' | '.join(k+'='+v['value'] for k,v in row.items()))
            lines.append('Barcodes: '+str(page['barcodes'] if page['barcodes'] is not None else 'Decoder not installed'))
            lines.append('OCR words: '+' '.join(w['text'] for w in page['words']))
        self.output.setPlainText('\n'.join(lines))
    def export(self):
        if not self.result:return
        path,_=QFileDialog.getSaveFileName(self,'Export unverified extraction','extraction.json','JSON (*.json)')
        if path:
            try:
                with open(path,'x',encoding='utf-8') as f: json.dump(self.result,f,indent=2)
            except OSError as exc: self.status.setText(str(exc))
