"""Local onboarding preferences only; never claims an active AI connection."""
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QLabel, QLineEdit, QRadioButton,
    QButtonGroup, QPushButton, QHBoxLayout, QWidget, QFormLayout)

class AgentSetup(QWidget):
    def __init__(self, settings, saved):
        super().__init__(); self.settings=settings; self.saved=saved
        l=QVBoxLayout(self)
        intro=QLabel('Configure your quality workspace'); intro.setObjectName('heading'); l.addWidget(intro)
        text=QLabel('Choose how you intend to operate DocArchWizard. You can change this later in Agent Studio. Configure the local model under Agent Studio → Local AI runtime.'); text.setWordWrap(True); l.addWidget(text)
        form=QFormLayout(); self.company=QLineEdit(str(settings.value('company',''))); self.company.setPlaceholderText('Organization name (optional)'); form.addRow('Organization',self.company); l.addLayout(form)
        self.intelligent=QRadioButton('Intelligent mode — recommended for future full functionality'); self.standard=QRadioButton('Standard mode — continue without AI'); self.group=QButtonGroup(self); self.group.addButton(self.intelligent); self.group.addButton(self.standard)
        l.addWidget(self.intelligent); info=QLabel('Planned: independent document interpretation, company knowledge, handwriting and contextual analysis. Local conversational inference is optional; document interpretation and qualification remain pending.'); info.setWordWrap(True); l.addWidget(info)
        l.addWidget(self.standard); warning=QLabel('Without AI, intelligent extraction and contextual analysis are limited. Deterministic comparisons, manual review and history remain available.'); warning.setWordWrap(True); l.addWidget(warning)
        (self.standard if settings.value('agent_mode','intelligent')=='standard' else self.intelligent).setChecked(True)
        self.save=QPushButton('Save workspace preferences'); self.save.setObjectName('primary'); self.save.clicked.connect(self.apply); l.addWidget(self.save); l.addStretch()
    def apply(self):
        self.settings.setValue('company',self.company.text().strip()); self.settings.setValue('agent_mode','standard' if self.standard.isChecked() else 'intelligent'); self.settings.setValue('onboarding_complete',True); self.settings.sync(); self.saved()

def onboarding(window):
    if window.settings.value('onboarding_complete',False,type=bool): return
    dialog=QDialog(window); dialog.setWindowTitle('Welcome to DocArchWizard'); dialog.resize(620,420); layout=QVBoxLayout(dialog)
    layout.addWidget(AgentSetup(window.settings,dialog.accept)); accepted=dialog.exec()
    if accepted and window.settings.value('agent_mode','intelligent')=='intelligent':
        window.navigate('Agent Studio'); window.agent_tabs.setCurrentIndex(1)
    window.agent_setup.company.setText(str(window.settings.value('company','')))
    (window.agent_setup.standard if window.settings.value('agent_mode','intelligent')=='standard' else window.agent_setup.intelligent).setChecked(True)
