"""Small Qt Widgets client. No cloud access, OCR or write access to LIMS."""
import json
import os
from pathlib import Path
import sys
import tempfile
from PySide6.QtCore import Qt, QSettings, QThread, Signal, QSize, QTimer
from PySide6.QtGui import QImageReader, QPixmap, QFont, QColor, QBrush, QPalette
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QComboBox, QCheckBox, QLineEdit, QPlainTextEdit, QTableWidget,
    QTableWidgetItem, QHeaderView, QFileDialog, QMessageBox, QSplitter, QFormLayout,
    QTabWidget, QTabBar, QInputDialog, QScrollArea, QAbstractItemView, QStackedWidget,
    QListWidget, QSpinBox, QGroupBox, QFrame, QMenu, QToolBar, QToolButton, QStyle)
from .engine import Evidence, MockOrders, compare
from .fixtures import CASES, ORDERS, fixture_text
from .store import Ledger, MAX_FILE
from .workflows import Workflows
from .workflow_ui import WorkflowPanel, CorrectionPanel
from .setup_ui import AgentSetup, onboarding
from .knowledge_ui import KnowledgePanel
from .order_ui import AgentChat, OrderPanel
from .theme import THEMES, ACCENTS, appearance

def stylesheet(dark, accent, size, theme=None):
    t=theme or appearance('Dark' if dark else 'Light')
    bg,panel,ink,muted,edge,top,bottom=t.bg,t.panel,t.ink,t.muted,t.edge,t.top,t.bottom
    selected = '#ffffff'
    accent_top = QColor(accent).lighter(115).name()
    accent_bottom = QColor(accent).darker(118).name()
    return f"""
    QWidget {{color:{ink};font-size:{size}px;}}
    QLabel#heading {{font-size:{size+10}px;font-weight:700;}}
    QLabel#muted {{color:{muted};}} QLabel#metric {{font-size:{size+8}px;font-weight:700;color:{accent};}}
    QFrame#panel,QGroupBox {{background:{panel};border:1px solid {edge};border-radius:9px;}}
    QGroupBox {{margin-top:{size+12}px;padding:12px;padding-top:8px;}} QGroupBox::title {{subcontrol-origin:margin;subcontrol-position:top left;left:12px;padding:2px 5px;background:{bg};color:{ink};}}
    QWidget#settingsContent,QWidget#chatConversation,QWidget#workspaceRoot {{background:{bg};color:{ink};}}
    QLabel#settingsSection {{background:transparent;color:{ink};font-size:{size+3}px;font-weight:700;padding:4px 0;}}
    QDialog {{background:{bg};color:{ink};}}
    QScrollArea > QWidget > QWidget {{background:{bg};}}
    QPushButton#pipelineAction {{color:white;border:1px solid {accent};border-radius:25px;background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 {accent_top},stop:1 {accent_bottom});font-weight:700;}}
    QPushButton#pipelineAction:disabled {{background:{bottom};color:{muted};border-color:{edge};}}
    QLineEdit,QPlainTextEdit,QTableWidget,QComboBox,QSpinBox,QListWidget {{background:{panel};border:1px solid {edge};border-radius:5px;padding:5px;selection-background-color:{accent};selection-color:white;}}
    QPushButton {{border:1px solid {edge};border-radius:7px;padding:8px 12px;background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 {top},stop:1 {bottom});font-weight:600;}}
    QPushButton:hover {{border-color:{accent};}} QPushButton:pressed {{background:{edge};}} QPushButton:disabled {{color:{muted};}}
    QPushButton#primary {{background:{accent};color:white;border:1px solid {accent};}}
    QListWidget#navigation {{border:0;background:{panel};outline:0;}} QListWidget#navigation::item {{padding:11px 9px;border-radius:5px;}} QListWidget#navigation::item:selected {{background:{accent};color:white;}}
    QHeaderView::section {{background:{bottom};padding:7px;border:0;border-bottom:1px solid {edge};font-weight:600;}}
    QTableWidget {{alternate-background-color:{bg};gridline-color:{edge};}} QSplitter::handle {{background:{edge};width:4px;}}
    QProgressBar {{background:{bottom};border:1px solid {edge};border-radius:8px;text-align:center;min-height:17px;}} QProgressBar::chunk {{background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 {accent_top},stop:1 {accent_bottom});border-radius:7px;}}
    QMenuBar,QMenu,QStatusBar {{background:{panel};color:{ink};}} QMenu::item:selected {{background:{accent};color:white;}}
    QTabWidget::pane {{background:{panel};border:1px solid {edge};border-radius:6px;top:-1px;}}
    QTabBar::tab {{color:{ink};background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 {top},stop:1 {bottom});border:1px solid {edge};border-top-left-radius:8px;border-top-right-radius:8px;padding:9px 15px;margin-right:4px;min-height:18px;}}
    QTabBar::tab:selected {{color:{selected};background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 {accent_top},stop:1 {accent_bottom});border-color:{accent};}}
    QTabBar::tab:hover:!selected {{border-color:{accent};}} QTabBar::tab:disabled {{color:{muted};}}
    QToolBar#applicationMenuToolbar {{background:{panel};border:0;border-bottom:1px solid {edge};spacing:5px;padding:5px 9px;}}
    QToolButton {{color:{ink};border:1px solid {edge};border-radius:6px;padding:5px 10px;background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 {top},stop:1 {bottom});}}
    QToolButton:hover,QToolButton:focus {{border-color:{accent};}} QToolButton:pressed,QToolButton:checked {{background:{edge};}}
    QToolButton::menu-indicator {{image:none;}}
    QMenu {{border:1px solid {edge};padding:4px;}} QMenu::item {{padding:7px 25px 7px 10px;}} QMenu::separator {{height:1px;background:{edge};margin:4px;}}
    QComboBox QAbstractItemView {{background:{panel};color:{ink};border:1px solid {edge};selection-background-color:{accent};selection-color:white;outline:0;}}
    QScrollArea,QAbstractScrollArea {{background:{panel};border:1px solid {edge};border-radius:5px;}}
    QScrollBar:vertical {{background:{bg};width:12px;margin:0;}} QScrollBar:horizontal {{background:{bg};height:12px;margin:0;}}
    QScrollBar::handle {{background:{edge};border-radius:5px;min-height:24px;min-width:24px;}} QScrollBar::handle:hover {{background:{muted};}}
    QScrollBar::add-line,QScrollBar::sub-line {{width:0;height:0;}} QScrollBar::add-page,QScrollBar::sub-page {{background:none;}}
    QRadioButton {{spacing:8px;}} QRadioButton::indicator {{width:14px;height:14px;border:2px solid {muted};border-radius:9px;background:{panel};}}
    QRadioButton::indicator:checked {{background:{accent};border:4px solid {muted};width:10px;height:10px;}}
    QRadioButton::indicator:hover {{border-color:{accent};}}
    QCheckBox {{spacing:7px;}} QToolTip {{background:{panel};color:{ink};border:1px solid {edge};padding:4px;}}
    QLineEdit:focus,QPlainTextEdit:focus,QComboBox:focus,QSpinBox:focus {{border-color:{accent};}}
    QListWidget#navigation::item:selected {{background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 {accent_top},stop:1 {accent_bottom});color:white;}}
    QListWidget#navigation::item:hover:!selected {{background:{bottom};}}
    QPushButton#primary {{background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 {accent_top},stop:1 {accent_bottom});}}
    QPushButton#primary:disabled {{background:{bottom};color:{muted};border-color:{edge};}}
    """

class PreserveWorker(QThread):
    done = Signal(str, str)
    failed = Signal(str)
    def __init__(self, ledger, path):
        super().__init__()
        self.ledger, self.path = ledger, path
    def run(self):
        try:
            self.done.emit(self.ledger.preserve(self.path), Path(self.path).name)
        except Exception as exc:
            self.failed.emit(str(exc))

class MainWindow(QMainWindow):
    def __init__(self, ledger, identity=None, accounts=None, workspace=None):
        super().__init__()
        self.identity=identity; self.accounts=accounts
        self.ledger = ledger
        self.workflows = Workflows(ledger)
        self.settings = QSettings(str(workspace.preferences), QSettings.Format.IniFormat) if workspace else QSettings('D-ArchWizard', 'DocArchWizard')
        self.workspace = workspace
        self.digest = None
        self.source_name = ''
        self.worker = None
        self.audit_id = None
        self.setWindowTitle('DocArchWizard | Audit Studio — '+('DEVELOPMENT • disposable data' if workspace and workspace.development else 'prototype'))
        self.resize(1260, 820)
        root = QWidget(); root.setObjectName('workspaceRoot'); layout = QVBoxLayout(root); self.setCentralWidget(root)
        layout.setContentsMargins(12,10,12,8); layout.setSpacing(10)
        title = QLabel('DocArchWizard  /  Studio'); title.setObjectName('heading'); header=QHBoxLayout(); header.addWidget(title); header.addStretch()
        if identity is not None:
            profile=QPushButton(f'{identity.name} • {identity.role}'); profile.clicked.connect(lambda: self.navigate('Settings')); header.addWidget(profile)
            logout=QPushButton('Sign out'); logout.clicked.connect(self.close); header.addWidget(logout)
        layout.addLayout(header)
        status = QLabel('DEVELOPMENT • SYNTHETIC DATA ONLY • LOCAL MOCK LIMS ONLY'); status.setObjectName('muted'); layout.addWidget(status)
        self.workspace_tabs=QTabBar(); self.workspace_tabs.setExpanding(True)
        for name in ('Quality Workspace','The DocArchWizard','Agent Studio','Settings','Finance & ROI'): self.workspace_tabs.addTab(name)
        layout.addWidget(self.workspace_tabs)
        body = QHBoxLayout(); layout.addLayout(body,1)
        self.nav = QListWidget(); self.nav.setObjectName('navigation'); self.nav.setFixedWidth(185); body.addWidget(self.nav)
        self.tabs = QStackedWidget(); body.addWidget(self.tabs,1)
        self.pages = {}
        overview, ol = self.page('Overview', 'Audit activity and current prototype capabilities')
        self.overview_summary = QLabel('No audits recorded'); self.overview_summary.setObjectName('metric'); ol.addWidget(self.overview_summary)
        go = QPushButton('Open QA/QC Review'); go.clicked.connect(lambda: self.navigate('QA/QC Review')); ol.addWidget(go)
        ol.addWidget(QLabel('Audit records are local. A comparison match is not an approval.')); ol.addStretch()
        intake, il = self.page('Live Intake', 'Separate scanner and data entry workflow • synthetic only')
        self.intake_open = QPushButton('Open synthetic evidence for manual QA/QC'); self.intake_open.clicked.connect(self.open_source); il.addWidget(self.intake_open)
        self.intake_panel = WorkflowPanel(self.workflows,'intake',self.workflows_idle); il.addWidget(self.intake_panel,1)
        _, ql = self.page('QA/QC Pipeline', 'Pull preserved documents • independently verify against current mock LIMS')
        self.qa_panel = WorkflowPanel(self.workflows,'audit',self.workflows_idle); ql.addWidget(self.qa_panel,1)
        _, cl = self.page('Corrections', 'Review evidence, approve mock corrections and verify the result')
        self.correction_panel = CorrectionPanel(self.workflows,lambda: str(self.settings.value('reviewer_name','')),self.workflows_idle); cl.addWidget(self.correction_panel,1)
        audit, audit_layout = self.page('QA/QC Review', 'Original evidence • reference reconciliation • smart analysis')
        bar = QHBoxLayout(); audit_layout.addLayout(bar)
        self.open_btn = QPushButton('Open evidence'); self.open_btn.clicked.connect(self.open_source); bar.addWidget(self.open_btn)
        self.cases = QComboBox(); self.cases.addItems(list(CASES))
        self.demo_btn = QPushButton('Load demo case'); self.demo_btn.clicked.connect(self.load_demo); bar.addStretch()
        qualification=QGroupBox('Developer qualification scenarios'); qualification.setCheckable(True); qualification.setChecked(False); audit_layout.addWidget(qualification); qbody=QWidget(); qlayout=QHBoxLayout(qualification); qlayout.addWidget(qbody); qcontrols=QHBoxLayout(qbody); qcontrols.addWidget(self.cases); qcontrols.addWidget(self.demo_btn); qbody.hide(); qualification.toggled.connect(qbody.setVisible)
        split = QSplitter(Qt.Orientation.Horizontal); audit_layout.addWidget(split,1)
        self.audit_split = split
        left = QWidget(); ll = QVBoxLayout(left); split.addWidget(left)
        ll.addWidget(QLabel('Original document'))
        self.source_label = QLabel('No evidence loaded'); self.source_label.setWordWrap(True); ll.addWidget(self.source_label)
        self.preview = QLabel('Open a synthetic scan or load a demo.'); self.preview.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft); self.preview.setWordWrap(True)
        scroll = QScrollArea(); scroll.setWidgetResizable(True); scroll.setWidget(self.preview); ll.addWidget(scroll,1)
        right = QWidget(); rl = QVBoxLayout(right); split.addWidget(right); split.setSizes([420,620])
        manual=QGroupBox('Manual transcription (expand for advanced review)'); manual.setCheckable(True); manual.setChecked(False); rl.addWidget(manual); fields=QWidget(); ml=QVBoxLayout(manual); ml.addWidget(fields); fields.setVisible(False); manual.toggled.connect(fields.setVisible)
        form = QFormLayout(fields)
        self.labels = QLineEdit(); self.labels.setPlaceholderText('Manual label text; comma separates multiple labels'); form.addRow('Label candidates',self.labels)
        self.label_uncertain = QCheckBox('Unreadable / uncertain label'); form.addRow('',self.label_uncertain)
        self.selected = QLineEdit(); self.selected.setPlaceholderText('Optional independent work order'); form.addRow('Selected order',self.selected)
        self.sample = QLineEdit(); form.addRow('Sample identifier',self.sample)
        self.sample_uncertain = QCheckBox('Uncertain transcription'); form.addRow('',self.sample_uncertain)
        self.day = QLineEdit(); self.day.setPlaceholderText('YYYY-MM-DD'); form.addRow('Collection date',self.day)
        self.day_uncertain = QCheckBox('Uncertain transcription'); form.addRow('',self.day_uncertain)
        self.run_btn = QPushButton('Compare and record audit'); self.run_btn.setEnabled(False); self.run_btn.clicked.connect(self.run_audit); self.run_btn.setObjectName('primary'); rl.addWidget(self.run_btn)
        rl.addWidget(QLabel('Manual evidence review • deterministic checks')); self.metrics = QLabel('Not evaluated'); self.metrics.setObjectName('metric'); rl.addWidget(self.metrics); self.result = QLabel('No comparison yet'); self.result.setWordWrap(True); rl.addWidget(self.result)
        self.findings = self.table(['Field','Observed','Reference','Finding']); rl.addWidget(self.findings,1)
        self.details = QPlainTextEdit(); self.details.setReadOnly(True); self.details.setMinimumHeight(100); self.details.setMaximumHeight(160); rl.addWidget(self.details)
        self.findings.currentCellChanged.connect(self.show_finding)
        self.rows = []
        for name, desc in [('Regulatory','Regulatory lookup and classification are pending approved source access.'),('Agent Studio','Local AI model connection is optional; company knowledge and qualification remain separate.'),('Document Library','Manage blank COC templates and document profiles in Agent Studio.'),('Laboratory Rules','Configure and test profile-specific rules and exceptions in Agent Studio.'),('Integrations','Local mock LIMS only. No live credentials, network or external write access.')]:
            _, pl = self.page(name, desc); pl.addStretch()
        history, hl = self.page('Audit History', 'Recorded comparisons and reviewer notes')
        hb = QHBoxLayout(); hl.addLayout(hb)
        refresh = QPushButton('Refresh'); refresh.clicked.connect(self.refresh); hb.addWidget(refresh)
        review = QPushButton('Add review note'); review.clicked.connect(self.review); hb.addWidget(review)
        export = QPushButton('Export selected JSON'); export.clicked.connect(self.export); hb.addWidget(export); hb.addStretch()
        self.history = self.table(['ID','Recorded UTC','Work order','Result','Evidence']); hl.addWidget(self.history,1)
        self.history.currentCellChanged.connect(self.show_history)
        self.history_details = QPlainTextEdit(); self.history_details.setReadOnly(True); hl.addWidget(self.history_details,1)
        self.agent_setup=AgentSetup(self.settings,lambda: self.statusBar().showMessage("Workspace preferences saved; AI remains offline",5000))
        agent_page=self.tabs.widget(self.pages["Agent Studio"]); agent_tabs=QTabWidget(); self.agent_tabs=agent_tabs; agent_tabs.addTab(self.agent_setup,'Agent configuration'); self.knowledge_panel=KnowledgePanel(ledger); agent_tabs.addTab(self.knowledge_panel,'Document profiles & rules'); agent_page.layout().insertWidget(2,agent_tabs,1)
        for name in ('Document Library','Laboratory Rules'):
            btn=QPushButton('Open document profiles and rules'); btn.clicked.connect(lambda: (self.navigate('Agent Studio'),agent_tabs.setCurrentIndex(1))); self.tabs.widget(self.pages[name]).layout().insertWidget(2,btn)
        self.agent_chat=AgentChat(ledger,self.settings,self.workflows_idle,runtime_root=workspace.runtime if workspace else None,development=workspace.development if workspace else True); agent_tabs.addTab(self.agent_chat.runtime_settings,'Local AI runtime')
        _, chat_layout=self.page('The DocArchWizard','Your intelligent quality management assistant'); chat_layout.addWidget(self.agent_chat,1)
        _, order_layout=self.page('Work Order Qualification','Automatic structured reconciliation — synthetic only')
        self.order_panel=OrderPanel(ledger,self.agent_chat,lambda:self.navigate('The DocArchWizard'),self.refresh); order_layout.addWidget(self.order_panel,1)
        self.qa_panel.open_job.connect(self.open_workflow_review)
        self.qa_panel.discuss_job.connect(self.discuss_workflow_audit)
        from .document_scan_ui import DocumentScanPanel
        _, scan_layout=self.page("Document Scanner", "Local OCR and original document evidence")
        self.scan_panel=DocumentScanPanel(ledger,development=bool(workspace and workspace.development),on_saved=self.refresh); scan_layout.addWidget(self.scan_panel,1)
        self.simulator_panel=None
        if workspace and workspace.development:
            from .simulator_ui import SimulatorPanel
            _, simulator_layout=self.page("Synthetic Laboratory", "Development-only document generation")
            self.simulator_panel=SimulatorPanel(); simulator_layout.addWidget(self.simulator_panel,1)
        self.build_settings()
        from .impact_ui import ImpactPanel
        self.impact_panel=None
        if identity is None or identity.role=='Administrator':
            _, finance_layout=self.page('Finance & ROI','Measured operational value and period costs')
            self.impact_panel=ImpactPanel(ledger,self.settings,bool(workspace and workspace.development)); finance_layout.addWidget(self.impact_panel,1)
            self.nav.item(self.pages['Finance & ROI']).setHidden(True)
        else: self.workspace_tabs.setTabEnabled(4,False)
        if identity is not None and identity.role!='Administrator':
            self.tabs.widget(self.pages['Agent Studio']).setEnabled(False)
            self.workspace_tabs.setTabEnabled(2,False)
        for name in ('The DocArchWizard','Agent Studio','Settings'): self.nav.item(self.pages[name]).setHidden(True)
        self.nav.currentRowChanged.connect(self.tabs.setCurrentIndex)
        self.tabs.currentChanged.connect(self.sync_workspace)
        self.workspace_tabs.currentChanged.connect(self.switch_workspace)
        self.quality_page='Overview'
        self.statusBar().showMessage('Ready — prototype only')
        self.build_menu_toolbar()
        self.intake_panel.changed.connect(self.refresh_workflows); self.qa_panel.changed.connect(self.refresh_workflows); self.correction_panel.changed.connect(self.refresh_workflows)
        self.agent_chat.status.updated.connect(lambda _:self.refresh_agent_status())
        self.agent_chat.enable.toggled.connect(lambda _:self.refresh_agent_status())
        self.agent_status_timer=QTimer(self); self.agent_status_timer.timeout.connect(self.refresh_agent_status); self.agent_status_timer.start(1500)
        self.apply_preferences(); self.refresh(); self.refresh_agent_status()
        self.navigate(self.start_page.currentText())
        if self.remember_layout.isChecked():
            geometry=self.settings.value('geometry'); split_state=self.settings.value('audit_split')
            if geometry is not None: self.restoreGeometry(geometry)
            if split_state is not None: self.audit_split.restoreState(split_state)

    def build_menu_toolbar(self):
        file_menu=QMenu('File',self)
        file_menu.addAction('Open evidence',self.open_source)
        file_menu.addAction('Exit',self.close)
        edit_menu=QMenu('Edit',self)
        edit_menu.addAction('Settings',lambda:self.navigate('Settings'))
        help_menu=QMenu('Help',self)
        help_menu.addAction('Prototype limitations',lambda:QMessageBox.information(self,'Scope','Synthetic records only. Manual extraction; PDF rendering, OCR, barcode decoding and live LIMS are pending. Review notes are not approval.'))
        self.menus=(file_menu,edit_menu,help_menu)
        toolbar=QToolBar('Workspace',self); toolbar.setObjectName('applicationMenuToolbar')
        toolbar.setMovable(False); toolbar.setFloatable(False); toolbar.setIconSize(QSize(18,18))
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea,toolbar)
        self.menu_buttons=[]
        for menu,glyph in zip(self.menus,(QStyle.StandardPixmap.SP_FileIcon,QStyle.StandardPixmap.SP_FileDialogDetailedView,QStyle.StandardPixmap.SP_DialogHelpButton)):
            button=QToolButton(toolbar); button.setText(menu.title()); button.setAccessibleName(menu.title()); button.setToolTip(menu.title())
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon); button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
            button.setIcon(self.style().standardIcon(glyph)); button.setMenu(menu); button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            toolbar.addWidget(button); self.menu_buttons.append((button,glyph))

    def apply_theme_palette(self,dark,accent,theme=None):
        bg,panel,ink,muted,edge=('#111b2b','#1b293d','#edf4ff','#a9bdd4','#354963') if dark else ('#edf2f7','#ffffff','#20334a','#52677e','#c8d5e2')
        if theme: bg,panel,ink,muted,edge=theme.bg,theme.panel,theme.ink,theme.muted,theme.edge
        palette=QPalette()
        for role,value in {'Window':bg,'WindowText':ink,'Base':panel,'AlternateBase':bg,'Text':ink,'Button':panel,'ButtonText':ink,'Highlight':accent,'HighlightedText':'#ffffff','ToolTipBase':panel,'ToolTipText':ink,'PlaceholderText':muted,'Mid':edge}.items():
            palette.setColor(getattr(QPalette.ColorRole,role),QColor(value))
        for role in ('WindowText','Text','ButtonText'):
            palette.setColor(QPalette.ColorGroup.Disabled,getattr(QPalette.ColorRole,role),QColor(muted))
        self.setPalette(palette)
        # Explicit viewport backgrounds avoid native white scroll-area surfaces.
        for scroll in self.findChildren(QScrollArea):
            scroll.viewport().setPalette(palette); scroll.viewport().setAutoFillBackground(True)
        for button,glyph in self.menu_buttons:
            button.setIcon(self.style().standardIcon(glyph))

    def discuss_workflow_audit(self,jid):
        try:
            job=self.workflows.get(jid)
            audit=self.ledger.get(job['audit_id'])
            if audit['digest']!=job['digest'] or not self.ledger.verify(audit['digest']): raise ValueError('Audit evidence failed integrity verification.')
            self.agent_chat.focus_audit(audit['id'],'*'); self.navigate('The DocArchWizard')
            self.agent_chat.entry.setPlainText('Explain the findings of this audit and recommend next steps.'); self.agent_chat.entry.setFocus()
        except Exception as exc: QMessageBox.warning(self,'Audit unavailable',str(exc))

    def open_saved_audit(self,aid):
        row=self.ledger.get(aid)
        if not self.ledger.verify(row['digest']): raise ValueError('Audit evidence failed integrity verification.')
        self.refresh(); self.navigate('Audit History')
        for i in range(self.history.rowCount()):
            if self.history.item(i,0).text()==str(aid):
                self.history.setCurrentCell(i,0); self.show_history(); return
        # Older records remain reachable even outside the recent 200-row listing.
        payload=json.loads(row['payload']); i=self.history.rowCount(); self.history.insertRow(i)
        for j,v in enumerate((aid,row['created'],payload['order_id'] or 'BLOCKED','Match' if payload['clean'] else 'Review required',row['source_name'])):
            self.history.setItem(i,j,QTableWidgetItem(str(v)))
        self.history.setCurrentCell(i,0); self.show_history()

    def open_workflow_review(self, jid):
        self.correction_panel.open_job(jid); self.navigate("Corrections")

    def page(self, name, subtitle):
        widget=QWidget(); layout=QVBoxLayout(widget)
        heading=QLabel(name); heading.setObjectName('heading'); layout.addWidget(heading)
        caption=QLabel(subtitle); caption.setObjectName('muted'); caption.setWordWrap(True); layout.addWidget(caption)
        self.pages[name]=self.tabs.addWidget(widget); self.nav.addItem(name)
        return widget, layout

    def navigate(self, name):
        if name=='Finance & ROI' and self.impact_panel is None: return
        index=self.pages.get(name,self.pages['QA/QC Review']); self.nav.setCurrentRow(index); self.tabs.setCurrentIndex(index); self.sync_workspace(index)

    def sync_workspace(self,index):
        name=next((k for k,v in self.pages.items() if v==index),'Overview')
        group={'The DocArchWizard':1,'Agent Studio':2,'Settings':3,'Finance & ROI':4}.get(name,0)
        if group==0: self.quality_page=name
        self.nav.setVisible(group==0)
        old=self.workspace_tabs.blockSignals(True); self.workspace_tabs.setCurrentIndex(group); self.workspace_tabs.blockSignals(old)
    def switch_workspace(self,index):
        if index==4 and self.impact_panel is None: return
        self.navigate((self.quality_page,'The DocArchWizard','Agent Studio','Settings','Finance & ROI')[index])
    def build_settings(self):
        _, outer=self.page('Settings','Preferences are stored on this workstation only.')
        scroll=QScrollArea(); scroll.setWidgetResizable(True); outer.addWidget(scroll,1)
        content=QWidget(); content.setObjectName('settingsContent'); scroll.setWidget(content); layout=QVBoxLayout(content)
        def group(name):
            heading=QLabel(name); heading.setObjectName('settingsSection'); layout.addWidget(heading)
            box=QFrame(); box.setObjectName('panel'); form=QFormLayout(box); form.setContentsMargins(14,12,14,12); layout.addWidget(box); return form
        def choice(form,label,key,values,default):
            box=QComboBox(); box.addItems(values); value=self.settings.value(key,default); box.setCurrentText(value if value in values else default); form.addRow(label,box); return box
        appearance=group('Appearance')
        self.theme=choice(appearance,'Color theme','theme',list(THEMES),'Light')
        self.accent=choice(appearance,'Accent color','accent',['Theme default',*ACCENTS],'Theme default')
        self.font_size=QSpinBox(); self.font_size.setRange(11,24)
        try: self.font_size.setValue(int(self.settings.value('font_size',12)))
        except (TypeError,ValueError): self.font_size.setValue(12)
        appearance.addRow('Interface text size (px)',self.font_size)
        self.chat_font_size=QSpinBox(); self.chat_font_size.setRange(12,30); self.chat_font_size.setSuffix(' px'); self.chat_font_size.setValue(self.settings.value('chat_font_size',16,type=int)); appearance.addRow('Chat text size',self.chat_font_size)
        self.reduce_motion=QCheckBox('Reduce workflow animations'); self.reduce_motion.setChecked(self.settings.value('reduce_motion',False,type=bool)); appearance.addRow(self.reduce_motion)
        general=group('General / workspace')
        self.start_page=choice(general,'Startup page','start_page',['Overview','Live Intake','QA/QC Pipeline','QA/QC Review','Corrections','Audit History','The DocArchWizard','Agent Studio'],'QA/QC Review')
        self.remember_layout=QCheckBox('Restore window size and review panel layout'); self.remember_layout.setChecked(self.settings.value('remember_layout',True,type=bool)); general.addRow(self.remember_layout)
        self.enter_sends=QCheckBox('Enter sends chat (Shift+Enter adds a line; otherwise Ctrl+Enter sends)'); self.enter_sends.setChecked(self.settings.value('enter_sends',True,type=bool)); general.addRow(self.enter_sends)
        self.reviewer_name=QLineEdit(str(self.settings.value('reviewer_name',''))); self.reviewer_name.setMaxLength(120); general.addRow('Default reviewer name (unverified)',self.reviewer_name)
        storage=group('Storage and privacy'); location=QLabel(str(self.ledger.evidence.parent)); location.setWordWrap(True); location.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse); storage.addRow('Local data location',location); storage.addRow('Data handling',QLabel('Synthetic only • no cloud transfer')); storage.addRow('Workspace mode',QLabel('Disposable development session' if self.workspace and self.workspace.development else 'Persistent workspace'))
        limits=group('Performance'); limits.addRow('Import concurrency',QLabel('1 worker')); limits.addRow('Evidence limit',QLabel(f'{MAX_FILE//(1024*1024)} MiB')); self.runtime_summary=QLabel(); limits.addRow('AI runtime',self.runtime_summary); self.agent_chat.status.updated.connect(lambda _:self.refresh_runtime_summary())
        security=group('Users & Security')
        if self.identity is not None:
            security.addRow('Signed in',QLabel(self.identity.username+' • '+self.identity.role))
            if self.identity.role=='Administrator':
                from .accounts_ui import manage
                manage_button=QPushButton('Manage authorized users'); manage_button.clicked.connect(lambda:manage(self,self.accounts,self.identity)); security.addRow(manage_button)
            security.addRow(QLabel('Prototype local login. Operators have synthetic workspace access; granular operational roles are pending.'))
        future=group('Integrations and administration'); msg=QLabel('Scanner folders, granular role enforcement, backup, retention and approved LIMS configuration require future roadmap gates. No inactive settings are presented as operational.'); msg.setWordWrap(True); future.addRow(msg)
        buttons=QHBoxLayout(); save=QPushButton('Apply preferences'); save.setObjectName('primary'); save.clicked.connect(self.apply_preferences); buttons.addWidget(save)
        reset=QPushButton('Restore defaults'); reset.clicked.connect(self.reset_preferences); buttons.addWidget(reset); buttons.addStretch(); layout.addLayout(buttons); layout.addStretch()
        self.theme.currentTextChanged.connect(self.preview_appearance); self.accent.currentTextChanged.connect(self.preview_appearance)

    def reset_preferences(self):
        self.theme.setCurrentText('Light'); self.accent.setCurrentText('Theme default'); self.font_size.setValue(12); self.chat_font_size.setValue(16); self.start_page.setCurrentText('QA/QC Review'); self.remember_layout.setChecked(True); self.reviewer_name.clear(); self.reduce_motion.setChecked(False); self.enter_sends.setChecked(True); self.apply_preferences()

    def apply_preferences(self):
        values={'theme':self.theme.currentText(),'accent':self.accent.currentText(),'font_size':self.font_size.value(),'chat_font_size':self.chat_font_size.value(),'start_page':self.start_page.currentText(),'remember_layout':self.remember_layout.isChecked(),'reviewer_name':self.reviewer_name.text(),'reduce_motion':self.reduce_motion.isChecked(),'enter_sends':self.enter_sends.isChecked()}
        for key,value in values.items(): self.settings.setValue(key,value)
        self.settings.sync(); self.agent_chat.entry.enter_sends=values['enter_sends']; self.agent_chat.entry.setPlaceholderText('Discuss a finding, rule or exception… ('+('Enter sends; Shift+Enter adds a line' if values['enter_sends'] else 'Ctrl+Enter sends')+')'); t=appearance(values['theme'],values['accent']); self.preview_appearance(t)
        self.refresh_runtime_summary()
        self.statusBar().showMessage('Preferences applied',3000)

    def refresh_runtime_summary(self):
        self.runtime_summary.setText('Local CPU runtime files present • qualification required' if self.agent_chat.runtime.ready() else 'Not installed / no GPU required')

    def preview_appearance(self,t=None):
        t=t if hasattr(t,'bg') else appearance(self.theme.currentText(),self.accent.currentText())
        self.setStyleSheet(stylesheet(t.dark,t.accent,self.font_size.value(),t)); self.apply_theme_palette(t.dark,t.accent,t)
        self.agent_chat.configure_chat(t.dark,t.accent,self.chat_font_size.value(),t)
        for panel in (self.intake_panel,self.qa_panel): panel.configure(t.dark,self.reduce_motion.isChecked(),t)

    def workflows_idle(self):
        return self.worker is None and not any(getattr(self,name,None) and getattr(self,name).busy for name in ('intake_panel','qa_panel'))

    def refresh_agent_status(self):
        chat=self.agent_chat
        if chat.discovery is not None: state='AI setup in progress'
        elif not chat.enable.isChecked() or self.settings.value('agent_mode','intelligent')=='standard': state='AI disabled'
        elif not chat.runtime.ready(): state='AI runtime unavailable'
        elif chat.worker is not None: state='AI handling chat'
        else: state='AI available'
        self.qa_panel.canvas.agent_status=state+' • deterministic QA/QC'
        self.intake_panel.ai_status.setText(state+' • synthetic intake, no AI extraction')
        self.qa_panel.canvas.update()

    def refresh_workflows(self):
        self.intake_panel.refresh(); self.qa_panel.refresh(); self.correction_panel.refresh(); self.refresh()

    def table(self, headers):
        t = QTableWidget(0,len(headers)); t.setHorizontalHeaderLabels(headers)
        t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers); t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch); t.setAlternatingRowColors(True)
        return t

    def clear_source(self):
        self.digest = None; self.source_name = ''; self.run_btn.setEnabled(False)
        self.rows = []; self.metrics.setText('Not evaluated'); self.findings.setRowCount(0); self.details.clear(); self.result.setText('No comparison yet')
        for edit in (self.labels,self.selected,self.sample,self.day): edit.clear()
        for check in (self.label_uncertain,self.sample_uncertain,self.day_uncertain): check.setChecked(False)
        self.preview.clear(); self.preview.setTextFormat(Qt.TextFormat.PlainText); self.source_label.setText('Loading evidence...')

    def open_source(self):
        if not self.workflows_idle(): return
        path, _ = QFileDialog.getOpenFileName(self,'Open authorized synthetic evidence','','Evidence (*.png *.jpg *.jpeg *.pdf *.txt)')
        if not path: return
        if QMessageBox.question(self,'Prototype restriction','Confirm this is synthetic test evidence, not a customer or employer record.') != QMessageBox.StandardButton.Yes: return
        self.navigate('QA/QC Review'); self.clear_source(); self.intake_open.setEnabled(False); self.open_btn.setEnabled(False); self.demo_btn.setEnabled(False)
        self.worker = PreserveWorker(self.ledger,path); self.worker.done.connect(self.source_ready); self.worker.failed.connect(self.source_failed); self.worker.finished.connect(self.worker_finished); self.worker.start()

    def worker_finished(self):
        self.worker.deleteLater(); self.worker = None; self.intake_open.setEnabled(True); self.open_btn.setEnabled(True); self.demo_btn.setEnabled(True)

    def source_failed(self, message):
        self.source_label.setText('Evidence rejected'); QMessageBox.warning(self,'Evidence rejected',message)

    def source_ready(self, digest, name):
        self.digest, self.source_name = digest, name
        self.source_label.setText(f'{name}\nSHA-256: {digest}')
        path = self.ledger.evidence / digest
        ext = Path(name).suffix.lower()
        if ext == '.txt':
            with path.open('rb') as stream: text = stream.read(65537)
            self.preview.setTextFormat(Qt.TextFormat.PlainText); self.preview.setText(text[:65536].decode('utf-8',errors='replace') + ('\n[Preview truncated]' if len(text)>65536 else ''))
        elif ext in ('.png','.jpg','.jpeg'):
            reader = QImageReader(str(path)); reader.setDecideFormatFromContent(True); size = reader.size()
            if not size.isValid() or size.width()*size.height() > 24_000_000:
                self.preview.setText('Image unreadable or exceeds preview pixel limit.'); return
            reader.setScaledSize(size.scaled(1200,1600,Qt.AspectRatioMode.KeepAspectRatio)); image = reader.read()
            if image.isNull(): self.preview.setText('Image cannot be decoded.'); return
            self.preview.setPixmap(QPixmap.fromImage(image))
        else:
            self.preview.setText('PDF bytes preserved; in-app PDF rendering is not implemented. Use a PNG synthetic scan for visual review.'); return
        self.run_btn.setEnabled(True)

    def load_demo(self):
        if self.worker is not None: return
        self.clear_source(); name = self.cases.currentText()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                p = Path(tmp)/'synthetic-coc.txt'; p.write_text(fixture_text(name),encoding='utf-8'); digest = self.ledger.preserve(p)
            self.source_ready(digest,p.name)
            labels, selected, sample, day, uncertain, label_uncertain = CASES[name]
            self.labels.setText(','.join(labels)); self.selected.setText(selected); self.sample.setText(sample); self.day.setText(day)
            self.sample_uncertain.setChecked(uncertain); self.label_uncertain.setChecked(label_uncertain)
            self.navigate('QA/QC Review')
        except (OSError,ValueError) as exc: self.source_failed(str(exc))

    def run_audit(self):
        if not self.digest: return
        labels = self.labels.text().split(',') if self.labels.text() else []
        observed = {'sample_id':Evidence(self.sample.text(),self.sample_uncertain.isChecked()),'collection_date':Evidence(self.day.text(),self.day_uncertain.isChecked())}
        audit = compare(labels,self.selected.text(),observed,MockOrders(ORDERS),label_uncertain=self.label_uncertain.isChecked())
        try:
            self.audit_id = self.ledger.save(self.digest,self.source_name,audit,{'label_method':'manual text, not automatic barcode','label_candidates':labels,'selected_order':self.selected.text(),'label_uncertain':self.label_uncertain.isChecked(),'reference':'synthetic mock orders'})
        except Exception as exc: QMessageBox.warning(self,'Audit not saved',str(exc)); return
        self.rows = audit.findings; self.findings.setRowCount(len(self.rows))
        for i,f in enumerate(self.rows):
            for j,value in enumerate((f.field,f.observed,f.reference,f.state.value.upper())):
                item=QTableWidgetItem(value); item.setToolTip(value)
                if j==3:
                    color={'match':'#23794c','blocked':'#a93737','mismatch':'#a93737','missing':'#90610a','uncertain':'#90610a','invalid':'#a93737'}[f.state.value]
                    item.setBackground(QBrush(QColor(color))); item.setForeground(QBrush(QColor('#ffffff')))
                self.findings.setItem(i,j,item)
        self.result.setText(f'Audit #{self.audit_id} — '+('Exact comparison match (not approval)' if audit.clean else 'REVIEW REQUIRED'))
        matches=sum(f.state.value=='match' for f in self.rows)
        self.metrics.setText(f'{matches} matched   •   {len(self.rows)-matches} need review')
        self.findings.selectRow(0); self.refresh()

    def show_finding(self, row, *_):
        if 0 <= row < len(self.rows):
            f = self.rows[row]; self.details.setPlainText(f'{f.explanation}\nEvidence: {f.origin or "label selection"}; page {f.page}. No spatial coordinates available.')

    def refresh(self):
        self.history.setRowCount(0); self.history_details.clear()
        for r in self.ledger.recent():
            p=json.loads(r['payload']); i=self.history.rowCount(); self.history.insertRow(i)
            for j,v in enumerate((r['id'],r['created'],p['order_id'] or 'BLOCKED','Match' if p['clean'] else 'Review required',r['source_name'])): self.history.setItem(i,j,QTableWidgetItem(str(v)))

        self.overview_summary.setText(f'{self.history.rowCount()} recent recorded audits')

    def selected_id(self):
        item=self.history.item(self.history.currentRow(),0); return int(item.text()) if item else None

    def show_history(self,*_):
        aid=self.selected_id()
        if aid is not None:
            r=self.ledger.get(aid); r['payload']=json.loads(r['payload']); self.history_details.setPlainText(json.dumps(r,indent=2,ensure_ascii=False))

    def review(self):
        aid=self.selected_id()
        if aid is None: return
        if self.identity is not None: who,ok=self.identity.username,True
        else: who,ok=QInputDialog.getText(self,'Reviewer','Reviewer name (unverified local identity)', text=str(self.settings.value('reviewer_name','')))
        if not ok: return
        note,ok=QInputDialog.getMultiLineText(self,'Review note','Observation (not approval)')
        if ok:
            try: self.ledger.review(aid,who,note); self.show_history()
            except Exception as exc: QMessageBox.warning(self,'Note rejected',str(exc))

    def export(self):
        aid=self.selected_id()
        if aid is None: return
        path,_=QFileDialog.getSaveFileName(self,'Export audit',f'audit-{aid}.json','JSON (*.json)')
        if path:
            try:
                r=self.ledger.get(aid); r['payload']=json.loads(r['payload']); r['evidence_verified']=self.ledger.verify(r['digest'])
                with open(path,'x',encoding='utf-8') as f: json.dump(r,f,indent=2,ensure_ascii=False)
                self.statusBar().showMessage('Audit exported',5000)
            except Exception as exc: QMessageBox.warning(self,'Export failed (existing files are not overwritten)',str(exc))

    def closeEvent(self,event):
        scanner=getattr(self,"scan_panel",None)
        if scanner and scanner.worker and scanner.worker.isRunning():
            event.ignore(); self.statusBar().showMessage("Document scanning is still running."); return
        simulator=getattr(self,"simulator_panel",None)
        if simulator and simulator.worker and simulator.worker.isRunning():
            event.ignore(); self.statusBar().showMessage("Synthetic generation is still running."); return
        if self.worker is not None or self.intake_panel.busy or self.qa_panel.busy or self.agent_chat.worker is not None or self.agent_chat.discovery is not None: event.ignore(); self.statusBar().showMessage('A workflow is still running.'); return
        if self.settings.value('remember_layout',True,type=bool):
            self.settings.setValue('geometry',self.saveGeometry()); self.settings.setValue('audit_split',self.audit_split.saveState())
        else:
            self.settings.remove('geometry'); self.settings.remove('audit_split')
        self.agent_chat.unload(); self.settings.sync(); super().closeEvent(event)

def launch():
    app=QApplication(sys.argv[:1]); app.setApplicationName('DocArchWizard')
    from .workspace import launch_workspace
    from .accounts import Accounts
    from .accounts_ui import sign_in
    with launch_workspace() as workspace:
        ledger=Ledger(workspace.data); accounts=Accounts(ledger)
        preferences=QSettings(str(workspace.preferences),QSettings.Format.IniFormat)
        identity=sign_in(accounts,preferences)
        if identity is None: return 0
        win=MainWindow(ledger,identity,accounts,workspace); win.show(); onboarding(win)
        result=app.exec()
        win.agent_chat.unload(); win.settings.sync()
        return result
