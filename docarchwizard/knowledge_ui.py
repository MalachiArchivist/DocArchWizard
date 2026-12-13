"""Manual template and rule authoring; AI suggestions remain offline."""
from copy import deepcopy
from PySide6.QtCore import Qt, QRectF, Signal
from PySide6.QtGui import QImageReader, QPainter, QColor, QPen
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QFormLayout,QLabel,QPushButton,QComboBox,QLineEdit,QPlainTextEdit,QFileDialog,QMessageBox,QInputDialog,QSplitter,QListWidget,QTabWidget,QDialog,QDialogButtonBox,QSpinBox,QDoubleSpinBox,QScrollArea)
from .knowledge import Knowledge, MODES

class TemplateView(QWidget):
    region=Signal(list)
    def __init__(self):
        super().__init__(); self.image=None; self.fields=[]; self.start=None; self.end=None; self.area=QRectF(); self.setMinimumSize(250,300)
    def load(self,path,filename,fields):
        self.image=None; self.fields=fields; self.start=self.end=None
        if filename.lower().endswith(('.png','.jpg','.jpeg')):
            reader=QImageReader(str(path)); size=reader.size()
            if size.isValid() and size.width()*size.height()<=24000000:
                size.scale(1200,1200,Qt.AspectRatioMode.KeepAspectRatio); reader.setScaledSize(size); self.image=reader.read()
        self.update()
    def paintEvent(self,event):
        p=QPainter(self); p.fillRect(self.rect(),self.palette().base()); self.area=QRectF()
        if self.image is None or self.image.isNull():
            p.drawText(self.rect(),Qt.AlignmentFlag.AlignCenter|Qt.TextFlag.TextWordWrap,'Image preview unavailable. PDF stored; use numeric regions until PDF rendering is implemented.'); return
        size=self.image.size(); size.scale(self.size(),Qt.AspectRatioMode.KeepAspectRatio); self.area=QRectF((self.width()-size.width())/2,(self.height()-size.height())/2,size.width(),size.height()); p.drawImage(self.area,self.image)
        p.setPen(QPen(QColor('#287cb8'),2)); p.setBrush(QColor(40,124,184,45))
        for f in self.fields:
            if f['page']!=1: continue
            x,y,w,h=f['rect']; a=self.area; r=QRectF(a.x()+x*a.width(),a.y()+y*a.height(),w*a.width(),h*a.height()); p.drawRect(r); p.drawText(r.topLeft(),f['label'])
        if self.start is not None and self.end is not None: p.drawRect(QRectF(self.start,self.end).normalized().intersected(self.area))
    def mousePressEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton and self.area.contains(event.position()): self.start=self.end=event.position(); self.update()
    def mouseMoveEvent(self,event):
        if self.start is not None: self.end=event.position(); self.update()
    def mouseReleaseEvent(self,event):
        if self.start is None: return
        r=QRectF(self.start,event.position()).normalized().intersected(self.area); a=self.area; self.start=self.end=None; self.update()
        if r.width()>4 and r.height()>4: self.region.emit([(r.x()-a.x())/a.width(),(r.y()-a.y())/a.height(),r.width()/a.width(),r.height()/a.height()])

class KnowledgePanel(QWidget):
    def __init__(self,ledger):
        super().__init__(); self.store=Knowledge(ledger); self.profile=None; self.template=None; self.data={'fields':[],'rules':[],'instructions':''}; self.loaded=None
        l=QVBoxLayout(self); info=QLabel('Create a COC profile, map fields, define rules and exceptions, then test and approve a local version. AI suggestions and OCR are offline. Synthetic templates only.'); info.setWordWrap(True); l.addWidget(info)
        bar=QHBoxLayout(); l.addLayout(bar); self.profiles=QComboBox(); bar.addWidget(self.profiles,1); self.versions=QComboBox(); bar.addWidget(self.versions); self.button(bar,'Load version',self.load); self.button(bar,'New profile',self.new)
        form=QFormLayout(); l.addLayout(form); self.name=QLineEdit(); form.addRow('Profile name',self.name); self.filename=QLabel('No template selected'); form.addRow('Template',self.filename); self.button(l,'Upload blank COC (PDF / image)',self.upload)
        tabs=QTabWidget(); l.addWidget(tabs,1); mapping=QWidget(); ml=QHBoxLayout(mapping); tabs.addTab(mapping,'Field mapping'); self.view=TemplateView(); ml.addWidget(self.view,1); self.view.region.connect(self.add_field); right=QVBoxLayout(); ml.addLayout(right,1); right.addWidget(QLabel('Drag a rectangle on the image or add a numeric region.')); self.fields=QListWidget(); right.addWidget(self.fields,1); self.button(right,'Add field',lambda:self.add_field()); self.button(right,'Edit selected field',self.edit_field); self.button(right,'Remove selected field',self.remove_field)
        rules=QWidget(); rl=QVBoxLayout(rules); tabs.addTab(rules,'Rules & exceptions'); self.rules=QListWidget(); rl.addWidget(self.rules); self.button(rl,'Add default rule or conditional exception',self.add_rule); self.button(rl,'Remove selected rule',lambda:self.remove_rule())
        instructions=QWidget(); il=QVBoxLayout(instructions); tabs.addTab(instructions,'Agent instructions'); note=QLabel('Tell the agent how your company works. Notes are saved, but do not execute as rules until explicitly mapped and approved.'); note.setWordWrap(True); il.addWidget(note); self.instructions=QPlainTextEdit(); self.instructions.setPlaceholderText('Example: Email is only required for private clients. Ask if client type is unknown.'); il.addWidget(self.instructions)
        footer=QHBoxLayout(); l.addLayout(footer); self.button(footer,'Save new draft version',self.save); self.button(footer,'Test saved version',self.test); self.button(footer,'Approve / restore saved version',self.approve); self.status=QLabel(); self.status.setWordWrap(True); l.addWidget(self.status); self.profiles.currentIndexChanged.connect(self.list_versions); self.refresh()
    def button(self,layout,label,fn):
        b=QPushButton(label); b.clicked.connect(lambda:fn()); layout.addWidget(b); return b
    def safe(self,fn):
        try: return fn()
        except Exception as exc: QMessageBox.warning(self,'Profile configuration',str(exc))
    def refresh(self):
        previous=self.profiles.blockSignals(True)
        try:
            self.profiles.clear()
            for r in self.store.profiles(): self.profiles.addItem(f"{r['name']} • draft v{r['version']} • approved {r['active'] or 'none'}",r['profile'])
        finally: self.profiles.blockSignals(previous)
        self.list_versions()
    def list_versions(self,*args):
        self.versions.clear(); p=self.profiles.currentData()
        if p:
            for v in self.store.versions(p): self.versions.addItem(str(v),v)
    def new(self):
        self.profile=self.template=self.loaded=None; self.data={'fields':[],'rules':[],'instructions':''}; self.name.clear(); self.filename.setText('No template selected'); self.instructions.clear(); self.draw(); self.status.setText('New unsaved profile')
    def load(self):
        def action():
            row=self.store.get(self.profiles.currentData(),self.versions.currentData()); self.profile=row['profile']; self.loaded=row; self.template=None; self.data=deepcopy(row['data']); self.name.setText(row['name']); self.filename.setText(row['filename']); self.instructions.setPlainText(self.data['instructions']); self.draw(); self.status.setText(f"Loaded immutable version {row['version']}; edits require a new draft.")
        self.safe(action)
    def upload(self):
        path,_=QFileDialog.getOpenFileName(self,'Blank synthetic COC','','Documents (*.pdf *.png *.jpg *.jpeg)')
        if path:
            from pathlib import Path
            self.template=path; self.filename.setText(Path(path).name); self.draw()
    def draw(self):
        self.fields.clear(); self.rules.clear()
        for f in self.data['fields']: self.fields.addItem(f"{f['label']} ({f['key']}) • page {f['page']}")
        for r in self.data['rules']:
            c=r.get('when'); self.rules.addItem(f"{r['field']}: {r['mode']}"+(f" when {c['field']} = {c['equals']}" if c else ' (default)')+f" • {r['source']}")
        path=self.template or (self.store.ledger.evidence/self.loaded['digest'] if self.loaded else '')
        self.view.load(path,self.filename.text(),self.data['fields'])
    def add_field(self,rect=None,index=None):
        old=self.data['fields'][index] if index is not None else {}; d=QDialog(self); d.setWindowTitle('Map document field'); f=QFormLayout(d); key=QLineEdit(old.get('key','')); key.setReadOnly(index is not None); label=QLineEdit(old.get('label','')); target=QLineEdit(old.get('target','')); page=QSpinBox(); page.setRange(1,100); page.setValue(old.get('page',1)); f.addRow('Field key (lowercase)',key); f.addRow('Display name',label); f.addRow('LIMS field (mapping only)',target); f.addRow('Page',page); boxes=[]
        for n,v in zip(('Left','Top','Width','Height'),rect or old.get('rect',[0,0,.2,.1])):
            b=QDoubleSpinBox(); b.setRange(0,1); b.setDecimals(4); b.setSingleStep(.01); b.setValue(v); f.addRow(n+' (0–1)',b); boxes.append(b)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel); buttons.accepted.connect(d.accept); buttons.rejected.connect(d.reject); f.addRow(buttons)
        if d.exec():
            from .knowledge import validate
            def action():
                data=deepcopy(self.data); value=dict(key=key.text().strip(),label=label.text().strip(),target=target.text().strip(),page=page.value(),rect=[b.value() for b in boxes]);
                if index is None: data['fields'].append(value)
                else: data['fields'][index]=value
                validate(data); self.data=data; self.draw()
            self.safe(action)
    def edit_field(self):
        i=self.fields.currentRow()
        if i>=0: self.add_field(index=i)
    def remove_field(self):
        i=self.fields.currentRow()
        if i<0:return
        key=self.data['fields'][i]['key']
        if any(r['field']==key or (r.get('when') or {}).get('field')==key for r in self.data['rules']): QMessageBox.warning(self,'Field','Remove dependent rules first.'); return
        self.data['fields'].pop(i); self.draw()
    def add_rule(self):
        keys=[f['key'] for f in self.data['fields']]
        if not keys: QMessageBox.information(self,'Rules','Map fields first.'); return
        d=QDialog(self); d.setWindowTitle('Rule or exception'); f=QFormLayout(d); field=QComboBox(); field.addItems(keys); mode=QComboBox(); mode.addItems(MODES); context=QComboBox(); context.addItems(['Always (default)']+keys); equals=QLineEdit(); source=QLineEdit(); f.addRow('Field',field); f.addRow('Requirement',mode); f.addRow('When',context); f.addRow('Equals (exact)',equals); f.addRow('Source / SOP / instruction',source); buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel); buttons.accepted.connect(d.accept); buttons.rejected.connect(d.reject); f.addRow(buttons)
        if d.exec():
            from .knowledge import validate
            def action():
                data=deepcopy(self.data); data['rules'].append(dict(field=field.currentText(),mode=mode.currentText(),when=None if context.currentIndex()==0 else dict(field=context.currentText(),equals=equals.text()),source=source.text())); validate(data); self.data=data; self.draw()
            self.safe(action)
    def remove_rule(self):
        i=self.rules.currentRow()
        if i>=0: self.data['rules'].pop(i); self.draw()
    def save(self):
        def action():
            self.data['instructions']=self.instructions.toPlainText(); p,v=self.store.save(self.name.text(),self.data,template=self.template,profile=self.profile,base_version=self.loaded['version'] if self.loaded else None); self.refresh(); self.profiles.setCurrentIndex(self.profiles.findData(p)); self.versions.setCurrentIndex(self.versions.findData(v)); self.load()
        self.safe(action)
    def test(self):
        def action():
            row=self.store.get(self.profiles.currentData(),self.versions.currentData()); d=QDialog(self); d.setWindowTitle('Test saved profile — manual transcription'); f=QFormLayout(d); edits={}
            for field in row['data']['fields']:
                e=QLineEdit(); e.setPlaceholderText('Blank = missing; ? = uncertain'); edits[field['key']]=e; f.addRow(field['label'],e)
            result=QPlainTextEdit(); result.setReadOnly(True); f.addRow(result)
            def run():
                values={k:e.text() for k,e in edits.items()}; findings=self.store.test(row['profile'],row['version'],values,[k for k,v in values.items() if v=='?']); result.setPlainText('\n'.join(f"{r['field']}: {r['state']} — {r['reason']}" for r in findings))
            self.button(f,'Evaluate rules',lambda:self.safe(run)); self.button(f,'Close',d.accept); d.resize(560,500); d.exec()
        self.safe(action)
    def approve(self):
        def action():
            p=self.profiles.currentData(); v=self.versions.currentData(); identity=getattr(self.window(),'identity',None)
            if identity is not None:
                if identity.role!='Administrator': raise ValueError('Administrator account required to approve profiles.')
                actor,ok=identity.username,True
            else: actor,ok=QInputDialog.getText(self,'Local approval','Reviewer name (not authenticated)')
            if not ok:return
            note,ok=QInputDialog.getMultiLineText(self,'Qualification note',f'Confirm manual test results for saved version {v}. This is not production qualification.')
            if not ok:return
            if QMessageBox.question(self,'Activate local profile',f'Approve or restore saved version {v}? Existing audit workflows remain synthetic and unchanged.')!=QMessageBox.StandardButton.Yes:return
            self.store.activate(p,v,actor,note); self.refresh(); self.status.setText(f'Local version {v} approved; no live automation enabled.')
        self.safe(action)
