"""Structured audit qualification and offline agent conversation panels."""
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QComboBox,QTableWidget,QTableWidgetItem,QHeaderView,QAbstractItemView,QPlainTextEdit,QInputDialog,QMessageBox)
from .order_audit import audit_order,demo_order
from .knowledge import Knowledge
from .agent_history import AgentHistory
from .agent_core import Agent
from .managed_ai import ManagedRuntime, MODEL_NAME
from .local_setup import Resources, physical_ram, preset
import os
import time
from .agent_actions import ActionGateway, parse_reply
from .batch_tools import BATCH_TOOLS, describe, result_text
from PySide6.QtCore import QThread, Signal, Qt, QTimer
from PySide6.QtGui import QShortcut, QKeySequence
from .theme import appearance
from .operation_memory import latest_receipt, explicit_operation, receipt_report, is_result_followup
from .audit_presentation import report_cards
from .workflows import Workflows
from .capabilities import registry, navigation_request, resolve_link, result_links, link, operation_request
from .application_intelligence import is_overview, snapshot, report
from PySide6.QtWidgets import QLineEdit,QSpinBox,QCheckBox,QScrollArea,QFrame,QGroupBox,QListWidget

class AgentWorker(QThread):
    answer=Signal(str,str)
    partial=Signal(str)
    failed=Signal(str)
    def __init__(self,ledger,provider,question,context,history,parent=None,session=None):
        super().__init__(parent); self.ledger=ledger; self.provider=provider; self.question=question; self.context=context; self.history=history; self.session=session
    def run(self):
        try:
            self.provider.progress=self.partial.emit
            reply=Agent(self.ledger,self.provider).ask(self.question,self.context,self.history,self.session)
            self.answer.emit(reply,MODEL_NAME)
        except Exception as exc: self.failed.emit(str(exc))
        finally: self.provider.progress=None

class DiscoveryWorker(QThread):
    found=Signal()
    progress=Signal(str)
    failed=Signal(str)
    def __init__(self,runtime,parent=None):
        super().__init__(parent); self.runtime=runtime
    def run(self):
        try: self.runtime.install(self.progress.emit); self.found.emit()
        except Exception as exc: self.failed.emit(str(exc))

class StatusLabel(QLabel):
    updated=Signal(str)
    def setText(self,text):
        super().setText(text); self.updated.emit(text)

class ChatComposer(QPlainTextEdit):
    submit=Signal()
    enter_sends=True
    def keyPressEvent(self,event):
        if event.key() in (Qt.Key.Key_Return,Qt.Key.Key_Enter) and (event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier)==(Qt.KeyboardModifier.NoModifier if self.enter_sends else Qt.KeyboardModifier.ControlModifier):
            if not event.isAutoRepeat(): self.submit.emit()
            event.accept(); return
        super().keyPressEvent(event)

class AgentChat(QWidget):
    def __init__(self,ledger,settings,changed=lambda:None,runtime_root=None,development=True):
        super().__init__(); self.ledger=ledger; self.settings=settings; self.history=AgentHistory(ledger); self.context='general'; self.session=self.history.new_session(); self.worker=None; self.discovery=None; self.gateway=ActionGateway(ledger); self.changed=changed; l=QVBoxLayout(self)
        self.status=StatusLabel('Local model optional • synthetic data only • operation-specific human approval'); self.status.setWordWrap(True); l.addWidget(self.status)
        self.development=development
        self.runtime=ManagedRuntime(runtime_root if runtime_root is not None else ledger.root)
        self.provider=None; self.pending_text=''; self.preview_label=None; self.started=0.; self.first_text=None
        self.idle_timer=QTimer(self); self.idle_timer.setSingleShot(True); self.idle_timer.timeout.connect(self.unload)
        self.chat_size=16; self.dark=False; self.chat_accent='#087eaa'; self.theme_tokens=appearance('Light')
        self.runtime_settings=QWidget(); config_layout=QVBoxLayout(self.runtime_settings); config_layout.setContentsMargins(0,0,0,0)
        runtime_status=QLabel(self.status.text()); runtime_status.setWordWrap(True); config_layout.addWidget(runtime_status); self.status.updated.connect(runtime_status.setText)
        self.enable=QCheckBox('Enable on-device AI (synthetic data only during qualification)'); self.enable.setChecked(settings.value('agent_managed_enabled',False,type=bool)); config_layout.addWidget(self.enable)
        self.enable.toggled.connect(self.toggle_agent)
        self.detect=QPushButton('Set up local AI' if not self.runtime.ready() else 'Verify / repair local AI'); self.detect.clicked.connect(self.discover); config_layout.addWidget(self.detect)
        ram=physical_ram(); defaults=preset(ram,os.cpu_count()); h=QHBoxLayout()
        self.mode=QComboBox(); self.mode.addItems(['Eco','Balanced','Performance','Custom']); self.mode.setCurrentText(settings.value('agent_performance_mode','Balanced')); h.addWidget(QLabel('Performance')); h.addWidget(self.mode)
        self.threads=QSpinBox(); self.threads.setRange(1,32); self.threads.setValue(settings.value('agent_threads',defaults.threads,type=int)); h.addWidget(QLabel('CPU threads')); h.addWidget(self.threads)
        self.context_size=QComboBox()
        for size in (2048,4096,8192): self.context_size.addItem(str(size),size)
        index=self.context_size.findData(settings.value('agent_context_size',defaults.context,type=int)); self.context_size.setCurrentIndex(max(0,index)); h.addWidget(QLabel('Context')); h.addWidget(self.context_size)
        config_layout.addLayout(h)
        self.mode.currentTextChanged.connect(self.apply_mode); self.apply_mode(self.mode.currentText())
        hardware=QLabel(('Detected RAM: %.1f GiB. '%(ram/1024**3) if ram else 'RAM detection unavailable. ')+'CPU inference; model stays warm briefly between messages.'); hardware.setWordWrap(True); config_layout.addWidget(hardware)
        help_text=QLabel('One-time setup downloads the pinned llama.cpp CPU engine and Qwen 1.5B model (~1.2 GB). No separate application or server installation. After setup, inference runs offline.'); help_text.setWordWrap(True); config_layout.addWidget(help_text)
        body=QHBoxLayout(); l.addLayout(body,1)
        sidebar=QWidget(); sidebar.setMaximumWidth(240); side=QVBoxLayout(sidebar); side.setContentsMargins(0,0,8,0); body.addWidget(sidebar)
        new=QPushButton('New conversation'); new.clicked.connect(self.new_context); side.addWidget(new)
        side.addWidget(QLabel('Conversations')); self.session_list=QListWidget(); side.addWidget(self.session_list,1); self.session_list.itemActivated.connect(self.open_history_item)
        memory=QPushButton('Save memory note'); memory.clicked.connect(self.save_memory); side.addWidget(memory)
        settings_button=QPushButton('Agent settings'); settings_button.clicked.connect(lambda:self.window().navigate('Agent Studio')); side.addWidget(settings_button)
        main=QWidget(); l=QVBoxLayout(main); l.setContentsMargins(0,0,0,0); body.addWidget(main,1)
        shortcuts=QHBoxLayout(); l.addLayout(shortcuts)
        for text,question in [('Run QA/QC','Run QA/QC on the pending queue'),('Analyze findings','Analyze saved audit findings'),('Load demo batch','Load demos and run QA'),('Teach a rule','I want to teach you a company rule: ')]:
            if text=='Load demo batch' and not self.development: continue
            b=QPushButton(text); b.clicked.connect(lambda checked=False,q=question:self.compose(q)); shortcuts.addWidget(b)
        self.transcript=QScrollArea(); self.transcript.setWidgetResizable(True); self.transcript.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.conversation=QWidget(); self.conversation.setObjectName('chatConversation'); self.bubbles=QVBoxLayout(self.conversation); self.bubbles.setContentsMargins(14,14,14,14); self.bubbles.setSpacing(12); self.bubbles.addStretch(1); self.transcript.setWidget(self.conversation); l.addWidget(self.transcript,1)
        actions=QHBoxLayout(); self.pending_actions=QComboBox(); actions.addWidget(self.pending_actions,1); self.review_action=QPushButton('Review requested operation'); self.review_action.clicked.connect(self.approve_action); actions.addWidget(self.review_action); l.addLayout(actions); self.reload_actions()
        history_row=QHBoxLayout(); self.chat_history=QComboBox(); history_row.addWidget(self.chat_history,1)
        open_chat=QPushButton('Open conversation'); open_chat.clicked.connect(self.open_conversation); history_row.addWidget(open_chat)
        add_memory=QPushButton('Save memory note'); add_memory.clicked.connect(self.save_memory); history_row.addWidget(add_memory)
        history_widget=QWidget(self); history_widget.setLayout(history_row); history_widget.hide(); self.reload_conversations()
        self.entry=ChatComposer(); self.entry.enter_sends=self.settings.value('enter_sends',True,type=bool); self.entry.submit.connect(self.send); self.entry.setPlaceholderText('Discuss a finding, rule or exception… (Enter sends; Shift+Enter adds a line)'); self.entry.setMaximumHeight(84); l.addWidget(self.entry)
        h=QHBoxLayout(); self.general=QPushButton('General conversation'); self.general.clicked.connect(self.general_context); h.addWidget(self.general); self.new_chat=QPushButton('New conversation'); self.new_chat.clicked.connect(self.new_context); h.addWidget(self.new_chat); self.stop=QPushButton('Stop'); self.stop.setEnabled(False); self.stop.clicked.connect(self.stop_generation); h.addWidget(self.stop); self.send_button=QPushButton('Send'); self.send_button.setObjectName('primary'); self.send_button.clicked.connect(self.send); h.addWidget(self.send_button,1); l.addLayout(h); self.escape_shortcut=QShortcut(QKeySequence('Escape'),self); self.escape_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut); self.escape_shortcut.activated.connect(self.stop_generation); self.refresh()
    def discover(self):
        if self.discovery is not None or self.worker is not None: return
        self.unload()
        if QMessageBox.question(self,'Set up local AI','Download and verify the local inference engine and model (approximately 1.2 GB)? Only public software/model files are downloaded; no company data is uploaded.')!=QMessageBox.StandardButton.Yes: return
        self.discovery=DiscoveryWorker(self.runtime,self); self.detect.setEnabled(False); self.send_button.setEnabled(False)
        self.discovery.found.connect(self.show_models); self.discovery.progress.connect(self.status.setText); self.discovery.failed.connect(lambda error:self.status.setText('Setup failed: '+error))
        self.discovery.finished.connect(self.discovery_done); self.discovery.start(); self.status.setText('Preparing local intelligence…')
    def show_models(self):
        self.detect.setText('Verify / repair local AI'); self.enable.setChecked(True); self.status.setText('Local AI installed. Send a message to test inference.')
    def discovery_done(self):
        worker=self.discovery; self.discovery=None; self.detect.setEnabled(True); self.send_button.setEnabled(True)
        if worker: worker.deleteLater()
    def toggle_agent(self,enabled):
        self.settings.setValue('agent_managed_enabled',enabled)
        if not enabled:
            if self.worker is not None: self.stop_generation()
            else: self.unload()
    def apply_mode(self,mode):
        from .local_setup import performance_preset
        if mode!='Custom':
            r=performance_preset(physical_ram(),os.cpu_count(),mode)
            self.threads.setValue(r.threads); self.context_size.setCurrentIndex(self.context_size.findData(r.context))
        self.threads.setEnabled(mode=='Custom'); self.context_size.setEnabled(mode=='Custom')
        self.settings.setValue('agent_performance_mode',mode)
    def unload(self):
        self.idle_timer.stop()
        if self.worker is not None: return
        if self.provider is not None:
            self.provider.close(); self.provider=None
    def stop_generation(self):
        if self.worker is not None:
            self.worker.provider.cancel(); self.stop.setEnabled(False); self.status.setText('Stopping generation…')
    def configure_chat(self,dark,accent,size,theme=None):
        self.theme_tokens=theme or appearance('Dark' if dark else 'Light'); self.dark=dark; self.chat_accent=accent; self.chat_size=max(12,min(30,int(size))); self.refresh()
    def scroll_latest(self):
        QTimer.singleShot(0,self._scroll_latest)
    def _scroll_latest(self):
        bar=self.transcript.verticalScrollBar(); bar.setValue(bar.maximum())
    def bubble(self,role,stamp,text,operation_id=None,links=()):
        user=role=='user'; system=role=='runtime'
        row=QWidget(); h=QHBoxLayout(row); h.setContentsMargins(0,0,0,0); h.setSpacing(0)
        frame=QFrame(); frame.setObjectName('chatBubble'); v=QVBoxLayout(frame); v.setContentsMargins(15,11,15,12); v.setSpacing(5)
        bg=self.chat_accent if user else self.theme_tokens.panel
        fg='#ffffff' if user else self.theme_tokens.ink
        edge=bg if user else self.theme_tokens.edge
        frame.setStyleSheet(f'QFrame#chatBubble {{background:{bg};border:1px solid {edge};border-radius:13px;}} QLabel {{background:transparent;color:{fg};font-size:{self.chat_size}px;}}')
        who='You' if user else ('Operation notice' if system else 'The DocArchWizard')
        title=QLabel(who+('  ·  '+stamp if stamp else '')); title.setTextFormat(Qt.TextFormat.PlainText); title.setStyleSheet(f'font-size:{max(11,self.chat_size-3)}px;font-weight:600;'); title.setWordWrap(True); v.addWidget(title)
        summary,marker,technical=text.partition('\n\n--- Audit details ---\n\n') if not user else (text,'','')
        body=QLabel(summary); body.setTextFormat(Qt.TextFormat.PlainText); body.setWordWrap(True); body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse); v.addWidget(body)
        if operation_id is not None and not user:
            try:
                receipt=latest_receipt(self.ledger,self.session,operation_id)
                if receipt:
                    body.hide(); self.add_audit_cards(v,report_cards(receipt)); marker=''
            except (ValueError, OSError, KeyError):
                body.setText('Saved operation details could not be verified. Inspect Audit History.'); marker=''
        if marker:
            detail=QLabel(technical); detail.setTextFormat(Qt.TextFormat.PlainText); detail.setWordWrap(True); detail.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse); detail.hide()
            toggle=QPushButton('View audit details'); toggle.setCheckable(True); toggle.toggled.connect(detail.setVisible); toggle.toggled.connect(lambda checked:toggle.setText('Hide audit details' if checked else 'View audit details')); v.addWidget(toggle); v.addWidget(detail)
        if system:
            pending=re.match(r'Operation #(\d+) requested\.',text)
            if pending and self.development and int(pending.group(1)) in self.gateway.pending() and self.gateway.get(int(pending.group(1)))['session']==self.session:
                aid=int(pending.group(1)); button=QPushButton('Review authorization'); button.clicked.connect(lambda checked=False,key=aid:self.review_inline(key)); v.addWidget(button)
        if not user:
            for item in links if isinstance(links,list) else ():
                if not isinstance(item,dict) or not isinstance(item.get('label'),str): continue
                button=QPushButton(item['label']); button.clicked.connect(lambda checked=False,target=item:self.follow_link(target)); v.addWidget(button)
        if user: h.addStretch(1)
        h.addWidget(frame,4)
        if not user: h.addStretch(1)
        self.bubbles.insertWidget(self.bubbles.count()-1,row); return body
    def add_audit_cards(self, layout, report):
        def label(text, parent, strong=False):
            item=QLabel(str(text)); item.setTextFormat(Qt.TextFormat.PlainText); item.setWordWrap(True)
            item.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            if strong: item.setStyleSheet('font-weight:600;')
            parent.addWidget(item); return item
        def panel():
            card=QFrame(); card.setObjectName('auditResultCard')
            card.setStyleSheet(f'QFrame#auditResultCard {{background:{self.theme_tokens.bg};border:1px solid {self.theme_tokens.edge};border-radius:9px;}}')
            inner=QVBoxLayout(card); inner.setContentsMargins(12,8,12,8); inner.setSpacing(5)
            return card,inner
        label(f"Operation #{report['request_id']} · Saved QA/QC results",layout,True)
        metrics=QHBoxLayout(); layout.addLayout(metrics)
        for name,key in [('Work orders','total'),('No findings','passed'),('Need review','review'),('Not verified / audited','unverified')]:
            card,inner=panel(); label(name,inner); number=label(report[key],inner,True); number.setStyleSheet(f'font-size:{self.chat_size+7}px;font-weight:600;'); metrics.addWidget(card,1)
        label('Findings requiring attention',layout,True)
        if not report['findings']: label('No non-matching findings in the verified audits.',layout)
        for f in report['findings']:
            card,inner=panel(); layout.addWidget(card)
            heading=label(f"{f['title']} · Audit #{f['audit_id']}",inner,True)
            color=('#ffaaaa' if self.dark else '#a32b32') if f['state']=='mismatch' else ('#ffd08a' if self.dark else '#805312')
            heading.setStyleSheet(f'color:{color};font-weight:600;')
            comparison=QHBoxLayout(); inner.addLayout(comparison)
            for name,value in [('Original COC',f['observed']),('Mock LIMS',f['reference'])]:
                column=QVBoxLayout(); comparison.addLayout(column,1); label(name,column); label(value,column,True)
            label(f['action'],inner)
            buttons=QHBoxLayout(); inner.addLayout(buttons)
            evidence=QPushButton('Inspect original'); evidence.clicked.connect(lambda checked=False, finding=f:self.inspect_receipt_evidence(finding)); buttons.addWidget(evidence)
            correction=QPushButton('Open current record'); correction.clicked.connect(lambda checked=False, finding=f:self.open_receipt_record(finding)); buttons.addWidget(correction)
        queue=QPushButton('Open QA/QC pipeline'); queue.clicked.connect(lambda:self.follow_link(link('qa','Open QA/QC pipeline'))); layout.addWidget(queue)
        details=QWidget(); detail_layout=QVBoxLayout(details)
        for r in report['records']:
            label(f"Audit #{r['audit_id'] or '—'} · {r['order_id']} · {r['state_at_execution']} · {r['integrity']}",detail_layout)
            if r['audit_id'] and r['integrity']=='verified':
                btn=QPushButton('Open saved audit'); btn.clicked.connect(lambda checked=False,aid=r['audit_id']:self.follow_link(link('saved_audit','Open audit',aid))); detail_layout.addWidget(btn)
        details.hide(); toggle=QPushButton('View record identifiers'); toggle.setCheckable(True); toggle.toggled.connect(details.setVisible); toggle.toggled.connect(lambda checked:toggle.setText('Hide record identifiers' if checked else 'View record identifiers')); layout.addWidget(toggle); layout.addWidget(details)
        label('Saved synthetic results, not a new audit or current compliance claim. No live Element records accessed.',layout)
    def inspect_receipt_evidence(self,finding):
        try:
            audit=self.ledger.get(finding['audit_id']); job=Workflows(self.ledger).get(finding['job_id'])
            if audit['digest']!=job['digest'] or not self.ledger.verify(audit['digest']): raise ValueError('Original evidence no longer verifies.')
            source=Workflows(self.ledger).original(job)
            text='\n'.join(f"{key.replace('_',' ').title()}: {value}" for key,value in source.items())
            dialog=QMessageBox(self); dialog.setWindowTitle('Original synthetic COC'); dialog.setTextFormat(Qt.TextFormat.PlainText); dialog.setText(text); dialog.exec()
        except Exception as exc: self.status.setText('Evidence unavailable: '+str(exc))
    def open_receipt_record(self,finding):
        try:
            job=Workflows(self.ledger).get(finding['job_id'])
            if job['order_id']!=finding['order_id']: raise ValueError('Record identity changed.')
            self.window().open_workflow_review(job['id'])
        except Exception as exc: self.status.setText('Record unavailable: '+str(exc))
    def refresh(self):
        from datetime import datetime
        self.preview_label=None
        while self.bubbles.count()>1:
            item=self.bubbles.takeAt(0); item.widget().hide(); item.widget().deleteLater()
        for r in self.history.messages(self.session):
            try: stamp=datetime.fromisoformat(r['created']).astimezone().strftime('%b %d, %I:%M %p')
            except ValueError: stamp=r['created']
            role='runtime' if r['model']=='DocArchWizard runtime' else r['role']
            try: links=json.loads(r.get('links','[]'))
            except (ValueError,TypeError): links=[]
            self.bubble(role,stamp,r['message'],r.get('operation_id'),links)
        if self.worker is not None and self.worker.context==self.context:
            self.preview_label=self.bubble('assistant','Generating…',self.pending_text or 'Thinking…')
        self.scroll_latest()
    def partial(self,text):
        if self.worker is None or self.worker.provider.cancelled.is_set(): return
        if self.first_text is None:
            self.first_text=time.monotonic(); self.status.setText(f'Generating • first text in {self.first_text-self.started:.1f}s')
        self.pending_text=text
        if self.context==self.worker.context:
            if self.preview_label is None: self.refresh()
            else: self.preview_label.setText(text); self.scroll_latest()
    def general_context(self):
        self.context='general'; self.refresh(); self.status.setText('General conversation • explicit approval for operations')
    def new_context(self):
        if self.worker is not None: return
        self.session=self.history.new_session(); self.context='general'; self.reload_conversations(); self.reload_actions(); self.refresh(); self.status.setText('New conversation • previous messages kept locally')
    def reload_conversations(self):
        self.chat_history.clear(); self.chat_history.addItem('Current conversation',self.session); self.session_list.clear(); self.session_list.addItem('Current conversation'); self.session_list.item(0).setData(Qt.ItemDataRole.UserRole,self.session)
        for row in self.history.sessions():
            if row['session']!=self.session:
                self.chat_history.addItem(f"{row['latest'][:16]} • {row['count']} messages",row['session']); self.session_list.addItem(f"{row['latest'][:16]} • {row['count']} messages"); self.session_list.item(self.session_list.count()-1).setData(Qt.ItemDataRole.UserRole,row['session'])
    def compose(self,question):
        self.entry.setPlainText(question); self.entry.setFocus()
    def open_history_item(self,item):
        if self.worker is not None: return
        self.session=item.data(Qt.ItemDataRole.UserRole); self.context='general'; self.reload_conversations(); self.reload_actions(); self.refresh()
    def open_conversation(self):
        if self.worker is not None: return
        session=self.chat_history.currentData()
        if session:
            self.session=session; self.context='general'; self.reload_conversations(); self.reload_actions(); self.refresh()
    def save_memory(self):
        from .agent_memory import save_note
        if self.worker is not None: return
        note,ok=QInputDialog.getMultiLineText(self,'Save persistent memory','Advisory note for future conversations (not an approved audit rule):')
        if not ok: return
        try:
            path=save_note(self.ledger.root,note); self.status.setText('Memory saved locally: '+str(path))
        except (OSError,ValueError) as exc: self.status.setText(str(exc))
    def capability_registry(self):
        identity=getattr(self.window(),'identity',None)
        return registry(self.development,identity is None or identity.role=='Administrator')

    def follow_link(self,item):
        try:
            cap,record=resolve_link(self.ledger,self.capability_registry(),item)
            window=self.window()
            if cap.page:
                if cap.page not in window.pages: raise ValueError('Page is not installed.')
                window.navigate(cap.page)
            elif cap.key=='saved_audit': window.open_saved_audit(record['id'])
            elif cap.key=='record': window.open_workflow_review(record['id'])
            else:
                source=Workflows(self.ledger).original(record)
                dialog=QMessageBox(self); dialog.setWindowTitle('Verified original synthetic COC'); dialog.setTextFormat(Qt.TextFormat.PlainText); dialog.setText(json.dumps(source,indent=2,ensure_ascii=False)); dialog.exec()
        except Exception as exc: self.status.setText('Navigation unavailable: '+str(exc))

    def runtime_message(self,text,links=(),operation_id=None):
        self.history.message(text,self.context,'assistant','DocArchWizard runtime',self.session,operation_id=operation_id,links=links)
        self.reload_conversations(); self.reload_actions(); self.refresh()
        self.status.setText('Operation requested • approval required' if text.startswith('Operation #') and 'requested.' in text else 'Application response • no new operation executed')

    def host_request(self,question,prior):
        # Host-owned requests work without inference and do not trust model prose.
        try:
            target=navigation_request(question,self.ledger,self.capability_registry())
            if target:
                self.runtime_message('Open the requested application destination using this button.',[target]); return True
            action=operation_request(question,self.context,prior,self.ledger,self.capability_registry())
            if action:
                aid=self.gateway.propose(action,session=self.session)
                self.runtime_message(f'Operation #{aid} requested. No operation executed; review and explicitly authorize it.'); return True
            if re.fullmatch(r'(?:what can you do|show(?: me)? (?:your )?capabilities|list (?:your )?tools)[.!?]?',question.strip(),re.I):
                caps=self.capability_registry().available()
                self.runtime_message('Available application capabilities:\n'+ '\n'.join(f'• {c.label}'+(' (authorization required)' if c.scope=='approval' else '') for c in caps),[link(c.key,'Open '+c.label) for c in caps if c.page]); return True
            if self.context=='general' and is_result_followup(question):
                requested=explicit_operation(question)
                receipt=latest_receipt(self.ledger,self.session,requested)
                if receipt:
                    self.runtime_message(receipt_report(receipt),operation_id=receipt['request_id']); return True
                if requested is not None:
                    self.runtime_message(f'No completed operation #{requested} is available.'); return True
            if is_overview(question,self.context) or (self.context=='general' and re.fullmatch(r'(?:show(?: me)?|list|display) (?:the |all )?(?:discrepancies|findings|errors|issues|failed audits)[.!?]?',question.strip(),re.I)):
                data=snapshot(self.ledger,question)
                self.runtime_message(report(data),[link('qa','Open QA/QC pipeline'),link('corrections','Open corrections'),*result_links(self.ledger,data)]); return True
        except Exception as exc:
            self.runtime_message('Request not completed: '+str(exc)); return True
        return False

    def send(self):
        if self.worker is not None or self.discovery is not None: return
        question=self.entry.toPlainText().strip(); context=self.context
        if not question: return
        try:
            active=self.enable.isChecked() and self.settings.value('agent_mode','intelligent')!='standard'
            config=Resources(self.threads.value(),self.context_size.currentData(),False) if active else None
            prior=self.history.messages(self.session); self.history.message(question,context,session=self.session); self.entry.clear(); self.entry.setFocus(); self.refresh()
            if self.host_request(question,prior): return
            if active and not self.runtime.ready():
                self.status.setText("Local AI not installed. Click Set up local AI."); return
            if not active:
                self.status.setText('Saved offline. Enable on-device AI in intelligent mode to receive replies.'); return
            self.settings.setValue('agent_threads',config.threads); self.settings.setValue('agent_context_size',config.context); self.settings.sync()
            self.idle_timer.stop()
            if self.provider is not None and (self.provider.resources!=config or self.provider.cancelled.is_set()): self.unload()
            if self.provider is None:
                self.provider=self.runtime.provider(config); self.provider.keep_loaded=True
            self.pending_text=''; self.started=time.monotonic(); self.first_text=None
            self.worker=AgentWorker(self.ledger,self.provider,question,context,prior,self,session=self.session)
            self.worker.partial.connect(self.partial)
            self.worker.answer.connect(self.receive); self.worker.failed.connect(self.failed); self.worker.finished.connect(self.done)
            self.send_button.setEnabled(False); self.stop.setEnabled(True); self.status.setText('The DocArchWizard is thinking…'); self.refresh(); self.worker.start()
        except (ValueError,RuntimeError) as e: self.status.setText(str(e))
    def receive(self,reply,model):
        if self.worker is not None and self.worker.provider.cancelled.is_set(): return
        context=self.worker.context if self.worker else self.context
        try:
            message,action=parse_reply(reply)
            operation_id=None
            if action is None and self.worker is not None:
                receipt=latest_receipt(self.ledger,self.session,explicit_operation(self.worker.question))
                if receipt and message==receipt_report(receipt): operation_id=receipt['request_id']
            if action is not None:
                raise ValueError('The language model cannot create an operation directly. Request the exact supported workflow in chat or use its application page.')
            if operation_id is not None:
                self.history.message(message,context,'assistant','DocArchWizard runtime',self.session,operation_id=operation_id)
            else:
                # Model text is advisory and cannot create authorization or execution receipts.
                if re.search(r"\b(?:i (?:have |just )?(?:requested|initiated|submitted|executed|completed|authorized|created|loaded)|awaiting your (?:approval|authorization)|please authorize (?:this|the) (?:action|operation|request))\b",message,re.I):
                    self.runtime_message('The model described an operation without a verified host receipt. Nothing was requested or executed. Use a supported command or open the relevant workspace.',[link('qa','Open QA/QC pipeline'),link('intake','Open intake')]); return
                self.history.message('AI advisory response — no application operation was requested or executed by this reply.\n\n'+message[:15800],context,'assistant',model,self.session)
            self.status.setText(f'Reply received in {time.monotonic()-self.started:.1f}s • verify against evidence before acting')
        except Exception as exc:
            self.runtime_message('No operation accepted: '+str(exc)); self.status.setText('Reply or proposal could not be accepted: '+str(exc))
    def reload_actions(self):
        self.pending_actions.clear()
        for aid in self.gateway.pending():
            row=self.gateway.get(aid)
            if not self.development or row.get('session')!=self.session: continue
            snap=row['snapshot']
            self.pending_actions.addItem(f"#{aid} • {snap['tool']} • {snap['order_id']}",aid)
        self.review_action.setEnabled(self.pending_actions.count()>0)
        if not self.pending_actions.count(): self.pending_actions.addItem('No pending agent operations',None)

    def review_inline(self,aid):
        self.reload_actions(); index=self.pending_actions.findData(aid)
        if index<0:
            self.status.setText('This operation has already been decided.'); self.refresh(); return
        self.pending_actions.setCurrentIndex(index); self.approve_action()
    def approve_action(self):
        aid=self.pending_actions.currentData()
        if aid is None: return
        if self.worker is not None or self.discovery is not None or not self.changed():
            self.status.setText('Wait for active workflows before authorizing an operation.'); return
        try:
            row=self.gateway.get(aid); snap=row['snapshot']
            if not self.development or row.get('session')!=self.session: raise ValueError('Operation is unavailable in this workspace or conversation.')
            if row['state']!='pending': raise ValueError('This request has already been decided.')
            identity=getattr(self.window(),'identity',None)
            if identity is not None: actor,ok=identity.username,True
            else: actor,ok=QInputDialog.getText(self,'Operation reviewer','Reviewer name (prototype identity is not authenticated):',text=str(self.settings.value('reviewer_name','')))
            if not ok: return
            if not actor.strip(): raise ValueError('Reviewer name is required.')
            if snap['tool'] in BATCH_TOOLS:
                text=describe(snap)+'\n\nAuthorization applies once. Synthetic data only.'
            else:
                description='Run independent QA/QC (records audit and workflow state)' if snap['tool']=='audit_job' else 'Commit evidence-supported correction and independently verify'
                changes='\n'.join(f"{k}: {snap['before'].get(k)} → {v}" for k,v in snap['changes'].items()) or 'No mock LIMS field changes.'
                text=f"{description}\n\nWork order: {snap['order_id']}\nRevision: {snap['revision']}\n{changes}\n\nLocal synthetic records only. Authorization applies to this exact operation once."
            dialog=QMessageBox(self); dialog.setWindowTitle('Authorize agent operation'); dialog.setTextFormat(Qt.TextFormat.PlainText); dialog.setText(text)
            approve=dialog.addButton('Authorize once',QMessageBox.ButtonRole.AcceptRole); deny=dialog.addButton('Deny request',QMessageBox.ButtonRole.DestructiveRole); cancel=dialog.addButton(QMessageBox.StandardButton.Cancel); dialog.setDefaultButton(cancel); dialog.exec()
            if dialog.clickedButton()==approve:
                if not self.changed(): raise ValueError('Another workflow is active; review this request again.')
                result=self.gateway.execute(aid,actor,confirmed=True)
                self.status.setText(f"Operation #{aid} completed")
                message=result_text(result) if result.get('tool') in BATCH_TOOLS else f"Operation #{aid} completed • {result['state']} • audit #{result['audit_id']}"
                self.history.message(message,self.context,'assistant','DocArchWizard runtime',row.get('session') or self.session,operation_id=aid)
                self.window().refresh_workflows()
            elif dialog.clickedButton()==deny:
                self.gateway.deny(aid,actor); self.status.setText(f'Operation #{aid} denied. Nothing executed.'); self.history.message(f'Operation #{aid} denied. Nothing executed.',self.context,'assistant','DocArchWizard runtime',row.get('session') or self.session)
            self.refresh()
        except Exception as exc: self.status.setText('Operation not completed: '+str(exc))
        finally: self.reload_actions()

    def failed(self,error):
        if self.worker is not None and self.worker.provider.cancelled.is_set(): self.status.setText('Generation stopped. No operation accepted.')
        else: self.status.setText('Reply failed: '+error)
    def done(self):
        worker=self.worker; self.worker=None; self.send_button.setEnabled(True); self.stop.setEnabled(False); self.pending_text=''
        if worker: worker.deleteLater()
        if not self.enable.isChecked() or (self.provider is not None and self.provider.cancelled.is_set()): self.unload()
        else: self.idle_timer.start({'Eco':15000,'Balanced':120000,'Performance':300000,'Custom':120000}.get(self.mode.currentText(),120000))
        self.reload_conversations(); self.refresh()
        if self.isVisible(): self.entry.setFocus()
    def focus_audit(self,audit_id,field):
        self.context=f'audit {audit_id}: {field}'[:200]; self.status.setText('Selected context • '+self.context); self.refresh()

class OrderPanel(QWidget):
    def __init__(self,ledger,chat,discuss,refresh):
        super().__init__(); self.ledger=ledger; self.knowledge=Knowledge(ledger); self.chat=chat; self.discuss=discuss; self.refresh_history=refresh; self.audit_id=None; self.rows=[]
        l=QVBoxLayout(self); l.addWidget(QLabel('Qualification only • synthetic COC and mock work order • no live Element access'))
        h=QHBoxLayout(); self.profiles=QComboBox(); h.addWidget(self.profiles,1); b=QPushButton('Refresh approved profiles'); b.clicked.connect(self.reload); h.addWidget(b); l.addLayout(h)
        b=QPushButton('Audit complete sample work order'); b.setObjectName('primary'); b.clicked.connect(self.run); l.addWidget(b)
        self.summary=QLabel('Ready'); self.summary.setWordWrap(True); l.addWidget(self.summary)
        self.table=QTableWidget(0,5); self.table.setHorizontalHeaderLabels(['Field / sample','COC','Mock LIMS','Finding','Explanation']); self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch); self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers); self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows); l.addWidget(self.table,1)
        h=QHBoxLayout(); b=QPushButton('Discuss selected finding'); b.clicked.connect(self.open_chat); h.addWidget(b); b=QPushButton('Record learning feedback'); b.clicked.connect(self.feedback); h.addWidget(b); l.addLayout(h); self.reload()
    def reload(self):
        self.profiles.clear(); self.profiles.addItem('No approved profile — demo only',None)
        for p in self.knowledge.profiles():
            if p['active']: self.profiles.addItem(f"{p['name']} • v{p['active']}",(p['profile'],p['active']))
    def run(self):
        try:
            selected=self.profiles.currentData(); profile=self.knowledge.get(*selected) if selected else None
            if profile and not self.ledger.verify(profile['digest']): raise ValueError('Profile template integrity failed')
            source,ref=demo_order(); audit=audit_order(source,lambda key:ref if key==ref['order_id'] else None,profile)
            with TemporaryDirectory() as tmp:
                path=Path(tmp)/'structured-demo-coc.txt'; path.write_text(json.dumps(source,indent=2),encoding='utf-8'); digest=self.ledger.preserve(path)
            self.audit_id=self.ledger.save(digest,path.name,audit,{'workflow':'structured qualification','reference':'mock LIMS','profile':audit.rule_version}); self.rows=list(audit.findings); self.table.setRowCount(len(self.rows))
            for i,f in enumerate(self.rows):
                for j,v in enumerate((f.field,f.observed,f.reference,f.state.value,f.explanation)):
                    item=QTableWidgetItem(v); item.setToolTip(v); self.table.setItem(i,j,item)
            self.summary.setText(f'{audit.order_id} • {len(self.rows)} checks • {sum(f.state.value!="match" for f in self.rows)} require review'); self.refresh_history()
        except Exception as e: self.summary.setText(str(e))
    def selected_field(self):
        i=self.table.currentRow(); return self.rows[i].field if self.audit_id and 0<=i<len(self.rows) else None
    def open_chat(self):
        field=self.selected_field()
        if field: self.chat.focus_audit(self.audit_id,field); self.discuss()
    def feedback(self):
        field=self.selected_field()
        if not field:return
        kind,ok=QInputDialog.getItem(self,'Learning feedback','Finding type',['false positive','missed error'],0,False)
        if not ok:return
        scope,ok=QInputDialog.getItem(self,'Scope','Proposed scope',['instance','client','profile','company','conditional'],0,False)
        if not ok:return
        note,ok=QInputDialog.getMultiLineText(self,'Explanation','Why should this finding be handled differently?')
        if not ok:return
        identity=getattr(self.window(),'identity',None)
        if identity is not None: actor,ok=identity.username,True
        else: actor,ok=QInputDialog.getText(self,'Reviewer','Reviewer name (not authenticated)')
        if not ok:return
        try: self.chat.history.feedback(self.audit_id,field,kind,scope,note,actor); self.chat.refresh(); self.summary.setText('Feedback saved as pending; no rules changed.')
        except ValueError as e: QMessageBox.warning(self,'Feedback',str(e))
