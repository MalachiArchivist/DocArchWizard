"""Administrator financial report, based only on explicit impact measurements."""
from PySide6.QtCore import QDate
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QFormLayout,QLabel,QDateEdit,
    QDoubleSpinBox,QPushButton,QCheckBox,QPlainTextEdit,QDialog,QDialogButtonBox,QLineEdit,QComboBox,QSpinBox,QMessageBox)
from .impact import ImpactLedger,CATEGORIES

class ImpactPanel(QWidget):
    def __init__(self,ledger,settings,development=False):
        super().__init__(); self.impact=ImpactLedger(ledger); self.settings=settings; self.development=development
        layout=QVBoxLayout(self); form=QFormLayout(); layout.addLayout(form)
        today=QDate.currentDate(); self.start=QDateEdit(QDate(today.year(),today.month(),1)); self.end=QDateEdit(today)
        for name,control in [('From',self.start),('Through',self.end)]:
            control.setCalendarPopup(True); control.setDisplayFormat('yyyy-MM-dd'); form.addRow(name,control)
        self.rate=self.money(form,'Loaded hourly labor cost','impact_rate'); self.cost=self.money(form,'Software cost for selected period','impact_cost'); self.other=self.money(form,'Other costs for selected period','impact_other')
        self.synthetic=QCheckBox('Show synthetic measurements only'); self.synthetic.setVisible(development); form.addRow(self.synthetic)
        note=QLabel('Estimated recovered labor capacity is not cash savings. Machine elapsed time is not employee time. Costs apply to the entire selected period. Missing measurements are never assumed to be zero labor.'); note.setWordWrap(True); layout.addWidget(note)
        btn=QPushButton('Calculate report'); btn.clicked.connect(self.refresh); layout.addWidget(btn)
        measure=QPushButton('Record observed labor measurement'); measure.clicked.connect(self.measure); layout.addWidget(measure)
        self.output=QPlainTextEdit(); self.output.setReadOnly(True); layout.addWidget(self.output,1); self.refresh()
    def money(self,form,label,key):
        control=QDoubleSpinBox(); control.setRange(0,100000000); control.setDecimals(2); control.setPrefix('$'); control.setValue(self.settings.value(key,0.0,type=float)); form.addRow(label,control); return control
    def refresh(self):
        for key,control in [('impact_rate',self.rate),('impact_cost',self.cost),('impact_other',self.other)]: self.settings.setValue(key,control.value())
        try:
            r=self.impact.report(self.start.date().toString('yyyy-MM-dd'),self.end.date().toString('yyyy-MM-dd'),hourly_cents=round(self.rate.value()*100),software_cents=round(self.cost.value()*100),other_cents=round(self.other.value()*100),synthetic=self.development and self.synthetic.isChecked())
            money=lambda n: 'Not measured' if n is None else f'${n/100:,.2f}'
            hours=lambda n: 'Not measured' if n is None else f'{n/3600:,.2f} hours'
            lines=['SYNTHETIC ONLY' if r['synthetic'] else 'PRODUCTION MEASUREMENTS ONLY',f"Measured operations: {r['operations']}",f"Recovered employee time: {hours(r['recovered_seconds'])}",f"Estimated labor value: {money(r['estimated_labor_value_cents'])}",f"Period expenses: {money(r['cost_cents'])}",f"Estimated net value: {money(r['estimated_net_value_cents'])}",f"ROI: {r['roi_percent']}%" if r['roi_percent'] is not None else 'ROI: Not available',f"Machine elapsed time: {hours(r['machine_seconds'])}",'','Department breakdown']
            for row in r['by_category']: lines.append(f"{row['category']}: {row['n']} operations; {hours(row['baseline']-row['human'])} recovered")
            if not r['operations']: lines.append('No qualified labor measurements in this period.')
            self.output.setPlainText('\n'.join(lines))
        except ValueError as exc: self.output.setPlainText(str(exc))

    def measure(self):
        dialog=QDialog(self); dialog.setWindowTitle('Record measured operation'); form=QFormLayout(dialog)
        key=QLineEdit(); form.addRow('Unique operation reference',key)
        version=QLineEdit(); form.addRow('Approved baseline version',version)
        category=QComboBox(); category.addItems(CATEGORIES); form.addRow('Department',category)
        day=QDateEdit(QDate.currentDate()); day.setCalendarPopup(True); form.addRow('Operation date',day)
        controls=[]
        for label in ('Baseline employee seconds','Observed employee seconds (including review)','Machine elapsed seconds'):
            control=QSpinBox(); control.setRange(0,86400*30); form.addRow(label,control); controls.append(control)
        confirm=QCheckBox('I confirm these are documented measurements, not guesses'); form.addRow(confirm)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel); form.addRow(buttons); buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(False); confirm.toggled.connect(buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled); buttons.accepted.connect(dialog.accept); buttons.rejected.connect(dialog.reject)
        if dialog.exec()!=QDialog.DialogCode.Accepted: return
        try:
            self.impact.record(key.text().strip(),day.date().toString('yyyy-MM-dd'),category.currentText(),*(c.value() for c in controls),version.text().strip(),synthetic=self.development)
            if self.development:self.synthetic.setChecked(True)
            self.refresh()
        except ValueError as exc: QMessageBox.warning(self,'Measurement not recorded',str(exc))
