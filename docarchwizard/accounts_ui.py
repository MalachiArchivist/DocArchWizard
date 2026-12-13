"""First-launch and local user administration dialogs."""
from PySide6.QtWidgets import (QDialog,QFormLayout,QLineEdit,QLabel,QPushButton,QMessageBox,QInputDialog,QComboBox,QVBoxLayout,QListWidget)

def password_field():
    field=QLineEdit(); field.setEchoMode(QLineEdit.EchoMode.Password); field.setMaxLength(256); return field

def sign_in(accounts,preferences=None):
    first=accounts.empty(); d=QDialog(); d.setWindowTitle('Create administrator' if first else 'Sign in to DocArchWizard'); d.resize(450,220); form=QFormLayout(d)
    from PySide6.QtCore import QSettings
    from .theme import appearance
    from .ui import stylesheet
    preferences=preferences if preferences is not None else QSettings('D-ArchWizard','DocArchWizard'); t=appearance(preferences.value('theme','Light'),preferences.value('accent','Theme default')); d.setStyleSheet(stylesheet(t.dark,t.accent,preferences.value('font_size',12,type=int),t))
    form.addRow(QLabel('Local prototype account • synthetic records only'))
    user=QLineEdit(); form.addRow('Username',user); name=QLineEdit()
    if first: form.addRow('Full name',name)
    pw=password_field(); form.addRow('Password',pw); confirm=password_field()
    if first: form.addRow('Confirm password (12+ characters)',confirm)
    status=QLabel(''); status.setWordWrap(True); form.addRow(status); go=QPushButton('Create account' if first else 'Sign in'); form.addRow(go); d.identity=None
    def submit():
        try:
            if first and pw.text()!=confirm.text(): raise ValueError('Passwords do not match.')
            identity=accounts.bootstrap(user.text(),name.text(),pw.text()) if first else accounts.authenticate(user.text(),pw.text())
            if identity is None: raise ValueError('Sign-in failed. Account may be temporarily locked.')
            d.identity=identity; d.accept()
        except ValueError as e: status.setText(str(e)); pw.clear(); confirm.clear()
    go.clicked.connect(submit); pw.returnPressed.connect(submit)
    return d.identity if d.exec()==QDialog.DialogCode.Accepted else None

def manage(parent,accounts,identity):
    pw,ok=QInputDialog.getText(parent,'Administrator verification','Confirm your password',QLineEdit.EchoMode.Password)
    if not ok:return
    try: accounts.users(identity,pw)
    except ValueError as exc: QMessageBox.warning(parent,'Access denied',str(exc)); return
    d=QDialog(parent); d.setWindowTitle('Authorized users'); d.resize(540,460); l=QVBoxLayout(d); listing=QListWidget(); l.addWidget(listing); rows=[]
    def refresh():
        rows[:]=accounts.users(identity,pw); listing.clear()
        for r in rows: listing.addItem(f"{r['name']} ({r['username']}) • {r['role']} • {'Active' if r['active'] else 'Disabled'}")
    def guard(fn):
        try: fn(); refresh()
        except ValueError as e: QMessageBox.warning(d,'Account management',str(e))
    def add():
        f=QDialog(d); f.setWindowTitle('Add authorized user'); lay=QFormLayout(f); u=QLineEdit(); n=QLineEdit(); p=password_field(); confirm=password_field(); role=QComboBox(); role.addItems(['Operator','Administrator'])
        for label,w in [('Username',u),('Full name',n),('Role',role),('Password',p),('Confirm password',confirm)]: lay.addRow(label,w)
        b=QPushButton('Create user'); lay.addRow(b); b.clicked.connect(f.accept)
        if f.exec()==QDialog.DialogCode.Accepted:
            if p.text()!=confirm.text(): raise ValueError('Passwords do not match.')
            accounts.create(identity,pw,u.text(),n.text(),p.text(),role.currentText())
    def selected():
        i=listing.currentRow()
        if i<0: raise ValueError('Select a user.')
        return rows[i]
    def toggle():
        r=selected(); accounts.set_active(identity,pw,r['username'],not r['active'])
    def reset():
        r=selected(); p,ok=QInputDialog.getText(d,'Reset password','New password (12+ characters)',QLineEdit.EchoMode.Password)
        if ok: accounts.reset(identity,pw,r['username'],p)
    for label,fn in [('Add user',add),('Enable / disable selected user',toggle),('Reset selected password',reset)]:
        b=QPushButton(label); b.clicked.connect(lambda checked=False,fn=fn:guard(fn)); l.addWidget(b)
    close=QPushButton('Close'); close.clicked.connect(d.accept); l.addWidget(close); refresh(); d.exec()
