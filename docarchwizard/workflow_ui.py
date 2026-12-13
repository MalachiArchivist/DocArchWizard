"""Two event-driven workflow displays. All records and scanner motion are synthetic."""
import json
from PySide6.QtCore import Qt, QThread, Signal, QVariantAnimation, QPointF, QRectF, QTimer
from PySide6.QtGui import QPainter, QColor, QPen, QBrush, QLinearGradient
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QProgressBar, QPlainTextEdit, QComboBox, QMessageBox, QInputDialog, QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView, QLineEdit, QCheckBox, QSplitter)
from .intake_ui import PipelineCanvas
from .pipeline_history import history

class Task(QThread):
    done=Signal(object)
    failed=Signal(str)
    def __init__(self, fn, parent):
        super().__init__(parent); self.fn=fn
    def run(self):
        try: self.done.emit(self.fn())
        except Exception as exc: self.failed.emit(str(exc))

class ScannerCanvas(QWidget):
    """Paper feeds through a scanner, then the extracted record travels to mock LIMS."""
    def __init__(self):
        super().__init__(); self.setMinimumHeight(220); self.position=None; self.route='incoming'; self.dark=False; self.active=False; self.counts=(0,0,0)
    def paintEvent(self,event):
        p=QPainter(self)
        try:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            w=self.width(); y=79; x=w*.26; end=w*.78
            from .theme import appearance
            t=getattr(self,'theme_tokens',None) or appearance('Dark' if self.dark else 'Light'); ink=QColor(t.ink); edge=QColor(t.edge); body=QColor(t.bottom)
            p.setPen(QPen(edge,3)); p.drawLine(QPointF(x+70,y),QPointF(end-50,y))
            p.setPen(QPen(edge,2)); p.setBrush(body); p.drawRoundedRect(QRectF(x-64,y-34,128,70),13,13)
            p.setBrush(QColor('#142b40')); p.drawRoundedRect(QRectF(x-46,y-9,92,12),4,4)
            p.setPen(QPen(QColor('#3ce4b4' if self.active else '#7994ae'),3)); p.drawLine(QPointF(x-36,y-3),QPointF(x+36,y-3))
            p.setPen(QPen(edge,2)); p.setBrush(body); p.drawRoundedRect(QRectF(end-48,y-40,96,80),13,13)
            p.setPen(QPen(QColor(t.accent),3)); p.drawRoundedRect(QRectF(end-29,y-24,58,40),5,5); p.drawLine(QPointF(end-16,y+25),QPointF(end+16,y+25))
            p.setPen(ink); p.drawText(QRectF(x-95,y+50,190,24),Qt.AlignmentFlag.AlignCenter,'Scanner / extraction'); p.drawText(QRectF(end-95,y+50,190,24),Qt.AlignmentFlag.AlignCenter,'Mock LIMS')
            p.drawText(QRectF(end-110,y+76,220,24),Qt.AlignmentFlag.AlignCenter,f'{self.counts[1]} records ready for QA/QC')
            if self.position is not None:
                progress=self.position
                if self.route=='incoming': xx=x; yy=y-58+58*progress
                elif self.route=='registered': xx=x+(end-x)*progress; yy=y
                else: xx=x; yy=y+70*progress
                p.setPen(QPen(QColor(t.accent),2)); p.setBrush(QColor('#ffffff')); p.drawRoundedRect(QRectF(xx-12,yy-17,24,34),3,3)
                p.drawLine(QPointF(xx-7,yy-6),QPointF(xx+7,yy-6)); p.drawLine(QPointF(xx-7,yy+2),QPointF(xx+7,yy+2))
        finally:
            p.end()

class WorkflowPanel(QWidget):
    changed=Signal()
    open_job=Signal(str)
    discuss_job=Signal(str)
    def __init__(self, workflows, mode, can_start):
        super().__init__(); self.workflows=workflows; self.mode=mode; self.can_start=can_start
        self.busy=False; self.reduced=False; self.worker=None; self.result=None; self.error=None; self.queue=[]; self.index=0; self.success=0; self.exceptions=0; self.errors=[]
        l=QVBoxLayout(self); self.canvas=ScannerCanvas() if mode=='intake' else PipelineCanvas(); l.addWidget(self.canvas)
        self.ai_status=QLabel('AI not configured'); self.ai_status.setWordWrap(True); l.addWidget(self.ai_status); self.ai_status.setVisible(mode=='intake')
        h=QHBoxLayout(); h.addStretch(); self.action=QPushButton('Scan demo documents' if mode=='intake' else '↓  Pull Files'); self.action.setMinimumSize(190,52)
        self.action.setObjectName('pipelineAction'); self.action.clicked.connect(self.start); h.addWidget(self.action); h.addStretch(); l.addLayout(h)
        self.progress=QProgressBar(); self.progress.setRange(0,1); l.addWidget(self.progress); self.status=QLabel('Ready'); self.status.setWordWrap(True); l.addWidget(self.status)
        if mode=='audit':
            seed=QPushButton('Load independent historical demo records'); seed.clicked.connect(self.seed); l.addWidget(seed); self.seed_button=seed
        self.history_summary=QLabel(); self.history_summary.setWordWrap(True); l.addWidget(self.history_summary)
        filters=QHBoxLayout(); self.history_search=QLineEdit(); self.history_search.setPlaceholderText('Search all saved work-order IDs'); filters.addWidget(self.history_search,1)
        self.history_filter=QComboBox(); self.history_filter.addItem('All dispositions','')
        for state in ('awaiting audit','qa review','registered','intake review'): self.history_filter.addItem(state.title(),state)
        filters.addWidget(self.history_filter); l.addLayout(filters)
        self.history_search.textChanged.connect(self.refresh); self.history_filter.currentIndexChanged.connect(self.refresh)
        self.results=QTableWidget(0,3); self.results.setHorizontalHeaderLabels(['Work order','Disposition','Action']); self.results.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch); self.results.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers); self.results.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows); l.addWidget(self.results,1)
        self.results.cellDoubleClicked.connect(self.open_result)
        self.open_button=QPushButton('Inspect selected audit'); self.open_button.clicked.connect(lambda: self.open_result(self.results.currentRow(),0)); l.addWidget(self.open_button); self.open_button.setEnabled(mode=='audit')
        if mode=='audit':
            discuss=QPushButton('Discuss selected audit with The DocArchWizard'); discuss.clicked.connect(self.discuss_selected); l.addWidget(discuss)
        self.animation=QVariantAnimation(self); self.animation.setStartValue(0.0); self.animation.setEndValue(1.0); self.animation.valueChanged.connect(self.move); self.animation.finished.connect(self.arrived)
        self.refresh()
    def configure(self,dark,reduced,theme=None): self.canvas.dark=dark; self.canvas.theme_tokens=theme; self.reduced=reduced; self.canvas.update()
    def refresh(self,*_):
        if self.busy: return
        rows,counts,pending=history(self.workflows.ledger,self.mode,search=self.history_search.text(),state=self.history_filter.currentData())
        total=sum(counts.values()); good=counts.get('registered',0) if self.mode=='audit' else total-counts.get('intake review',0)
        held=total-good
        self.canvas.counts=(pending if self.mode=='audit' else 0,good,held); self.canvas.update()
        selected=self.results.item(self.results.currentRow(),0) if self.results.currentRow()>=0 else None
        selected_id=selected.data(Qt.ItemDataRole.UserRole) if selected else None
        self.results.setRowCount(0)
        for job in rows: self.add_result(job,'')
        if not self.history_search.text() and not self.history_filter.currentData():
            for error in self.errors[-100:]: self.add_result(None,error)
        for row,job in enumerate(rows):
            if job['id']==selected_id: self.results.selectRow(row); break
        self.history_summary.setText(f'Workspace history • {total} unique work orders • {good} successful • {held} need review • showing {len(rows)} matching records (up to 500)')
        if not self.queue:
            self.status.setText(f'{pending} synthetic records awaiting independent QA/QC' if self.mode=='audit' else 'Synthetic scanner demonstration • no printer or Element connection')
    def seed(self):
        if self.busy or not self.can_start(): return
        try:
            for s in ('clean','transcription error','missing date','uncertain sample'): self.workflows.acquire(s,historical=True)
            self.changed.emit(); self.refresh()
        except Exception as e: QMessageBox.warning(self,'Historical demo',str(e))
    def start(self):
        if self.busy or not self.can_start(): return
        self.queue=['clean','transcription error','missing date','uncertain sample'] if self.mode=='intake' else [j['id'] for j in self.workflows.jobs('awaiting audit')]
        if not self.queue: self.status.setText('No records awaiting audit. Run intake or load historical demo records.'); return
        self.busy=True; self.index=self.success=self.exceptions=0; self.action.setEnabled(False); self.progress.setRange(0,len(self.queue)); self.progress.setValue(0); self.next()
    def next(self):
        self.canvas.counts=(len(self.queue)-self.index,self.success,self.exceptions); self.canvas.update()
        if self.index==len(self.queue):
            self.busy=False; self.action.setEnabled(True); self.status.setText(f'Latest batch complete • {self.success} successful • {self.exceptions} held / errors'); self.changed.emit(); return
        self.status.setText(f'{"Scanning" if self.mode=="intake" else "Pulling"} {self.index+1} of {len(self.queue)}'); self.animate('incoming')
    def animate(self,route):
        self.canvas.route=route; self.canvas.position=0.; self.canvas.update()
        if self.reduced:
            # Reduced motion skips animation entirely, but retains queued state transitions.
            QTimer.singleShot(0, self.arrived)
        else:
            self.animation.setDuration(620); self.animation.start()
    def move(self,v): self.canvas.position=float(v); self.canvas.update()
    def arrived(self):
        self.canvas.position=None; self.canvas.update()
        if self.canvas.route!='incoming': self.index+=1; self.progress.setValue(self.index); self.next(); return
        self.canvas.active=True; self.canvas.update(); self.result=None; self.error=None
        self.status.setText('Extracting and validating synthetic input…' if self.mode=='intake' else 'Rereading preserved original and comparing current mock record…')
        item=self.queue[self.index]; fn=(lambda:self.workflows.acquire(item)) if self.mode=='intake' else (lambda:self.workflows.audit(item))
        self.worker=Task(fn,self); self.worker.done.connect(self.receive); self.worker.failed.connect(self.fail); self.worker.finished.connect(self.finished); self.worker.start()
    def receive(self,result): self.result=result
    def fail(self,error): self.error=error
    def finished(self):
        self.worker.deleteLater(); self.worker=None; self.canvas.active=False
        ok=self.result is not None and self.result['state']==('awaiting audit' if self.mode=='intake' else 'registered')
        if ok: self.success+=1
        else: self.exceptions+=1
        msg=f'{self.result["order_id"]} → {self.result["state"]}' if self.result else f'Error: {self.error or "no result"}'
        if self.result is None: self.errors=(self.errors+[msg])[-100:]
        self.add_result(self.result,msg); self.status.setText(msg); self.changed.emit(); self.animate('registered' if ok else 'review')

    def add_result(self, job, message):
        row=self.results.rowCount(); self.results.insertRow(row)
        values=(job['order_id'][:17]+'…',job['state'].replace('_',' ').title(),'Inspect audit' if self.mode=='audit' else 'Intake result') if job else ('Processing error',message,'Retry after investigation')
        for col,value in enumerate(values):
            item=QTableWidgetItem(value); item.setToolTip(job['order_id'] if job else message)
            if job: item.setData(Qt.ItemDataRole.UserRole,job['id'])
            self.results.setItem(row,col,item)
    def open_result(self,row,*_):
        item=self.results.item(row,0) if row>=0 else None
        if self.mode=='audit' and item and item.data(Qt.ItemDataRole.UserRole): self.open_job.emit(item.data(Qt.ItemDataRole.UserRole))
    def discuss_selected(self):
        row=self.results.currentRow(); item=self.results.item(row,0) if row>=0 else None
        if self.mode=='audit' and item and item.data(Qt.ItemDataRole.UserRole): self.discuss_job.emit(item.data(Qt.ItemDataRole.UserRole))


class CorrectionPanel(QWidget):
    changed=Signal()
    def __init__(self, workflows, reviewer, can_start):
        super().__init__(); self.workflows=workflows; self.reviewer=reviewer; self.can_start=can_start; self.job=None; self.changes={}; self.focus_id=None
        l=QVBoxLayout(self); self.search=QLineEdit(); self.search.setPlaceholderText('Search pending work orders or sample IDs'); l.addWidget(self.search); self.search.textChanged.connect(self.refresh)
        self.orders=QComboBox(); l.addWidget(self.orders); self.orders.currentIndexChanged.connect(self.inspect)
        self.summary=QLabel('Select an audit'); self.summary.setObjectName('metric'); self.summary.setWordWrap(True); l.addWidget(self.summary)
        split=QSplitter(Qt.Orientation.Horizontal); l.addWidget(split,1)
        left=QWidget(); ll=QVBoxLayout(left); ll.addWidget(QLabel('Original evidence • independent reread')); self.details=QPlainTextEdit(); self.details.setReadOnly(True); ll.addWidget(self.details); split.addWidget(left)
        right=QWidget(); rl=QVBoxLayout(right); rl.addWidget(QLabel('Field-by-field comparison')); self.findings=QTableWidget(0,4); self.findings.setHorizontalHeaderLabels(['Field','Original','Mock LIMS','Finding']); self.findings.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch); self.findings.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers); self.findings.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows); rl.addWidget(self.findings,1)
        self.explanation=QLabel('Select a finding for details.'); self.explanation.setWordWrap(True); rl.addWidget(self.explanation); self.findings.currentCellChanged.connect(self.explain)
        self.proposal=QCheckBox('Approve evidence-supported collection date correction'); self.proposal.toggled.connect(self.update_commit); rl.addWidget(self.proposal)
        self.proposed=QLineEdit(); self.proposed.setPlaceholderText('YYYY-MM-DD'); self.proposed.textChanged.connect(self.update_commit); rl.addWidget(self.proposed); split.addWidget(right); split.setSizes([320,650])
        h=QHBoxLayout(); reload=QPushButton('Refresh queue'); reload.clicked.connect(self.refresh); h.addWidget(reload); self.commit=QPushButton('Review and commit mock correction'); self.commit.setObjectName('primary'); self.commit.clicked.connect(self.apply); h.addWidget(self.commit); l.addLayout(h); self.refresh()
    def open_job(self,jid):
        self.focus_id=jid; self.search.clear(); self.refresh()
    def refresh(self,*_):
        old=self.focus_id or self.orders.currentData(); self.orders.blockSignals(True); self.orders.clear(); query=self.search.text().strip().casefold()
        jobs=self.workflows.jobs('qa review')
        if self.focus_id and not any(j['id']==self.focus_id for j in jobs):
            try: jobs.insert(0,self.workflows.get(self.focus_id))
            except ValueError: self.focus_id=None
        for job in jobs:
            record=json.loads(job['record'] or '{}'); sample=record.get('sample_id',''); label=f"{job['order_id'][:17]}… • {sample or 'No sample ID'} • {job['state']}"
            if not query or query in (job['order_id']+' '+sample).casefold(): self.orders.addItem(label,job['id'])
        ix=self.orders.findData(old); self.orders.setCurrentIndex(ix if ix>=0 else 0); self.orders.blockSignals(False); self.inspect()
    def inspect(self,*_):
        self.job=None; self.changes={}; self.rows=[]; self.findings.setRowCount(0); self.proposal.setChecked(False); self.proposal.setEnabled(False); self.proposed.clear(); self.proposed.setEnabled(False); self.commit.setEnabled(False); self.explanation.setText('Select a finding for details.'); jid=self.orders.currentData()
        if not jid: self.summary.setText('No matching audits'); self.details.clear(); return
        try:
            job, proposals=self.workflows.proposals(jid); original=self.workflows.original(job); record=json.loads(job['record']); audit=self.workflows.evaluate(job,record); self.job=job; self.rows=list(audit.findings)
            self.details.setPlainText(f"SYNTHETIC CHAIN OF CUSTODY\n\nWork order: {original['order_id']}\nSample ID: {original['sample_id']}\nCollection date: {original['collection_date'] or 'Not recorded'}\nUncertain sample transcription: {'Yes' if original['uncertain'] else 'No'}\n\nIntegrity verified • original preserved")
            self.summary.setText(f'{sum(f.state.value=="match" for f in self.rows)} matched • {sum(f.state.value!="match" for f in self.rows)} need attention • {job["state"]}')
            for f in self.rows:
                r=self.findings.rowCount(); self.findings.insertRow(r)
                for c,v in enumerate((f.field.replace('_',' ').title(),f.observed or 'Not recorded',f.reference or 'Not recorded',f.state.value.title())):
                    item=QTableWidgetItem(v); item.setToolTip(f.explanation); self.findings.setItem(r,c,item)
                    if c==3: item.setForeground(QColor('#16805b' if f.state.value=='match' else '#c57b20'))
            self.changes={f.field:f.observed for f in proposals}; value=self.changes.get('collection_date',''); self.proposal.setEnabled(bool(value)); self.proposed.setEnabled(bool(value)); self.proposed.setText(value); self.proposal.setChecked(bool(value)); self.update_commit()
            if self.rows: self.findings.selectRow(0); self.explain(0)
        except Exception as e: self.job=None; self.changes={}; self.commit.setEnabled(False); self.summary.setText('Evidence unavailable'); self.details.setPlainText(str(e))
    def explain(self,row,*_):
        if 0<=row<len(getattr(self,'rows',[])): self.explanation.setText(self.rows[row].explanation)
    def update_commit(self,*_):
        self.commit.setEnabled(bool(self.job and self.proposal.isChecked() and self.changes.get('collection_date') and self.proposed.text()==self.changes['collection_date']))
    def apply(self):
        if not self.job or not self.commit.isEnabled() or not self.can_start(): return
        changes={'collection_date':self.proposed.text()}; identity=getattr(self.window(),'identity',None)
        if identity is not None: who,ok=identity.username,True
        else: who,ok=QInputDialog.getText(self,'Synthetic reviewer','Reviewer name (not authenticated)',text=self.reviewer())
        if not ok or not who.strip(): return
        before=json.loads(self.job['record']).get('collection_date',''); after=changes['collection_date']
        if QMessageBox.question(self,'Confirm mock correction',f'Collection date: {before} → {after}\nCommit to LOCAL MOCK LIMS and independently verify?')!=QMessageBox.StandardButton.Yes: return
        try:
            job=self.workflows.correct(self.job['id'],self.job['revision'],who,changes); self.focus_id=job['id']; self.changed.emit(); self.refresh(); QMessageBox.information(self,'Verification',f'Synthetic result: {job["state"]}')
        except Exception as e: QMessageBox.warning(self,'Correction rejected',str(e)); self.refresh()
