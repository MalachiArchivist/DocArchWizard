"""Review-only scanning workspace. No automatic approval or reference edits."""
import json
import shutil
from pathlib import Path
from PySide6.QtCore import QThread, Signal, QTimer
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QLineEdit,QFileDialog,QPlainTextEdit)
from .document_scan import scan

class ScanWorker(QThread):
    done=Signal(object); failed=Signal(str)
    def __init__(self,ledger,path,exe,parent):
        super().__init__(parent); self.ledger=ledger; self.path=path; self.exe=exe
    def run(self):
        try: self.done.emit(scan(self.ledger,self.path,self.exe or None))
        except Exception as exc: self.failed.emit(str(exc))

class BatchWorker(QThread):
    done=Signal(object); failed=Signal(str); progress=Signal(int,int,object)
    def __init__(self,ledger,path,exe,parent):
        super().__init__(parent); self.ledger=ledger; self.path=path; self.exe=exe
    def run(self):
        try:
            from .raster_review import run_batch
            self.done.emit(run_batch(self.ledger,self.path,self.exe or None,self.progress.emit))
        except Exception as exc: self.failed.emit(str(exc))

class DocumentScanPanel(QWidget):
    def __init__(self,ledger,development=False,on_saved=lambda:None):
        super().__init__(); self.ledger=ledger; self.worker=None; self.result=None; self.on_saved=on_saved; self.queue_root=None; self.queue_item=None; self.queue_success=False
        layout=QVBoxLayout(self)
        label=QLabel('Local OCR review. Original bytes are preserved. Extracted text is not approved and never writes to LIMS.'); label.setWordWrap(True); layout.addWidget(label)
        row=QHBoxLayout(); self.exe=QLineEdit(); self.exe.setPlaceholderText('Tesseract executable (optional if on PATH)'); row.addWidget(self.exe)
        browse=QPushButton('Browse…'); browse.clicked.connect(self.browse); row.addWidget(browse); layout.addLayout(row)
        self.start_button=QPushButton('Scan PDF or image'); self.start_button.clicked.connect(self.start); layout.addWidget(self.start_button)
        self.status=QLabel('Ready'); self.status.setWordWrap(True); layout.addWidget(self.status)
        self.output=QPlainTextEdit(); self.output.setReadOnly(True); layout.addWidget(self.output,1)
        self.export_button=QPushButton('Export unverified extraction JSON'); self.export_button.setEnabled(False); self.export_button.clicked.connect(self.export); layout.addWidget(self.export_button)
        self.batch_button=QPushButton('Scan and reconcile synthetic batch'); self.batch_button.setVisible(development); self.batch_button.clicked.connect(self.start_batch); layout.addWidget(self.batch_button)
        self.queue_button=QPushButton('Start automatic synthetic batch queue'); self.queue_button.setVisible(development); self.queue_button.clicked.connect(self.toggle_queue); layout.addWidget(self.queue_button)
        self.queue_timer=QTimer(self); self.queue_timer.setInterval(3000); self.queue_timer.timeout.connect(self.poll_queue)
        self.queue=None
        if development:
            from .batch_queue import BatchQueue
            self.queue=BatchQueue(ledger)
    def toggle_queue(self):
        if self.queue_timer.isActive():
            self.queue_timer.stop(); self.queue_button.setText('Start automatic synthetic batch queue'); return
        if self.queue is None: return
        path=QFileDialog.getExistingDirectory(self,'Choose parent folder containing completed synthetic batches')
        if not path:return
        self.queue_root=path; self.queue_timer.start(); self.queue_button.setText('Stop automatic queue (finish current batch)'); self.poll_queue()
    def poll_queue(self):
        if self.worker is not None: return
        exe=self.exe.text().strip()
        if not (Path(exe).is_file() if exe else shutil.which('tesseract')):
            self.status.setText('Configure Tesseract before starting the queue.'); self.queue_timer.stop(); self.queue_button.setText('Start automatic synthetic batch queue'); return
        try: path=self.queue.next(self.queue_root)
        except Exception as exc:
            self.status.setText(str(exc)); self.queue_timer.stop(); self.queue_button.setText('Start automatic synthetic batch queue'); return
        if path:
            self.queue_item=path; self.queue_success=False; self.run_batch_path(path)
    def start_batch(self):
        if self.queue is None or self.worker is not None or self.queue_timer.isActive(): return
        path=QFileDialog.getExistingDirectory(self,'Select generated synthetic batch folder')
        if not path:return
        self.run_batch_path(path)
    def run_batch_path(self,path):
        self.result=None; self.export_button.setEnabled(False); self.output.clear(); self.start_button.setEnabled(False); self.batch_button.setEnabled(False)
        self.status.setText('Scanning and reconciling independently…')
        self.worker=BatchWorker(self.ledger,path,self.exe.text().strip(),self)
        self.worker.progress.connect(self.batch_progress); self.worker.done.connect(self.batch_done); self.worker.failed.connect(self.status.setText)
        self.worker.finished.connect(self.batch_finished); self.worker.start()
    def batch_progress(self,index,total,result):
        self.status.setText(f'Processed {index}/{total} work orders'); self.output.appendPlainText(json.dumps(result))
    def batch_done(self,results):
        self.queue_success=all(r['state']!='failed' for r in results)
        self.status.setText(f"Finished: {sum('audit_id' in r for r in results)} saved reviews; {sum(r['state']=='failed' for r in results)} failures. See Audit History.")
        self.on_saved()
    def batch_finished(self):
        if self.queue_item:
            try: self.queue.finish(self.queue_item,self.queue_success)
            except Exception as exc: self.status.setText(str(exc))
            self.queue_item=None
        self.worker.deleteLater(); self.worker=None
        self.start_button.setEnabled(True); self.batch_button.setEnabled(True)
    def browse(self):
        path,_=QFileDialog.getOpenFileName(self,'Select trusted Tesseract executable')
        if path: self.exe.setText(path)
    def start(self):
        if self.worker is not None or self.queue_timer.isActive(): return
        path,_=QFileDialog.getOpenFileName(self,'Select original COC','','Documents (*.pdf *.png *.jpg *.jpeg)')
        if not path:return
        self.result=None; self.output.clear(); self.export_button.setEnabled(False); self.start_button.setEnabled(False); self.status.setText('Scanning locally…')
        self.worker=ScanWorker(self.ledger,path,self.exe.text().strip(),self); self.worker.done.connect(self.show_result); self.worker.failed.connect(self.status.setText); self.worker.finished.connect(self.single_finished); self.worker.start()
    def single_finished(self):
        self.worker.deleteLater(); self.worker=None; self.start_button.setEnabled(True)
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
