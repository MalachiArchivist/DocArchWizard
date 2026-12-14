import os
import tempfile
import shutil
import unittest
import time
import importlib.util
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')

@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'Qt not installed in test environment')
class UITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app=QApplication.instance() or QApplication([])
    def test_demo_and_audit(self):
        from docarchwizard.ui import MainWindow
        from docarchwizard.store import Ledger
        with tempfile.TemporaryDirectory() as tmp:
            w=MainWindow(Ledger(tmp))
            try:
                w.load_demo(); self.assertTrue(w.run_btn.isEnabled()); w.run_audit(); self.assertEqual(w.findings.rowCount(),2); self.assertEqual(w.history.rowCount(),1)
                w.cases.setCurrentText('Wrong order'); w.load_demo(); w.run_audit(); self.assertEqual(w.findings.rowCount(),1); self.assertIn('REVIEW REQUIRED',w.result.text()); self.assertEqual(w.history.rowCount(),2)
            finally: w.close()

    def test_settings_navigation_and_persistence(self):
        from PySide6.QtCore import QSettings
        from docarchwizard.ui import MainWindow
        from docarchwizard.store import Ledger
        with tempfile.TemporaryDirectory() as tmp:
            QSettings.setDefaultFormat(QSettings.Format.IniFormat)
            QSettings.setPath(QSettings.Format.IniFormat,QSettings.Scope.UserScope,tmp)
            w=MainWindow(Ledger(tmp))
            try:
                w.navigate('Settings'); self.assertEqual(w.tabs.currentIndex(),w.pages['Settings'])
                w.theme.setCurrentText('Dark'); w.accent.setCurrentText('Teal'); w.font_size.setValue(15)
                w.start_page.setCurrentText('Overview'); w.reviewer_name.setText('Synthetic reviewer'); w.apply_preferences()
                self.assertIn('#111b2b',w.styleSheet())
            finally: w.close()
            w=MainWindow(Ledger(tmp))
            try:
                self.assertEqual(w.theme.currentText(),'Dark'); self.assertEqual(w.font_size.value(),15)
                self.assertEqual(w.tabs.currentIndex(),w.pages['Overview']); self.assertEqual(w.reviewer_name.text(),'Synthetic reviewer')
                w.reset_preferences(); self.assertEqual(w.theme.currentText(),'Light')
            finally: w.close()

    def wait_idle(self, window, timeout=30):
        # Pump queued Qt signals and yield the Python GIL to the worker.
        deadline = time.monotonic() + timeout
        while not window.workflows_idle() and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(0.01)
        self.app.processEvents()
        return window.workflows_idle()

    def test_separate_workflow_panels(self):
        from docarchwizard.ui import MainWindow
        from docarchwizard.store import Ledger
        tmp = tempfile.mkdtemp()
        w=MainWindow(Ledger(tmp))
        try:
            w.intake_panel.configure(False,True); w.qa_panel.configure(False,True)
            w.navigate('Live Intake'); w.intake_panel.start()
            self.assertTrue(self.wait_idle(w), "Intake did not finish")
            self.assertFalse(w.intake_panel.busy)
            self.assertEqual(len(w.workflows.jobs('awaiting audit')),2)
            self.assertEqual(len(w.workflows.jobs('intake review')),2)
            self.assertEqual(w.ledger.recent(),[])
            w.navigate('QA/QC Pipeline'); w.qa_panel.start()
            self.assertTrue(self.wait_idle(w), "QA/QC did not finish")
            self.assertFalse(w.qa_panel.busy)
            self.assertEqual(len(w.workflows.jobs('registered')),1)
            self.assertEqual(len(w.workflows.jobs('qa review')),1)
            self.assertEqual(w.correction_panel.orders.count(),1)
            self.assertTrue(w.correction_panel.commit.isEnabled())
        finally:
            # Drain active work before closing the window or removing its SQLite files.
            if self.wait_idle(w):
                self.assertTrue(w.close())
                shutil.rmtree(tmp)
            else:
                self.fail(f"Worker did not drain; retaining test data at {tmp}")

    def test_structured_review_and_agent_preferences(self):
        from docarchwizard.ui import MainWindow
        from docarchwizard.store import Ledger
        with tempfile.TemporaryDirectory() as tmp:
            w=MainWindow(Ledger(tmp))
            try:
                j=w.workflows.acquire('transcription error',historical=True)
                j=w.workflows.audit(j['id']); w.qa_panel.add_result(j,'held'); w.qa_panel.open_result(0)
                p=w.correction_panel
                self.assertEqual(w.tabs.currentIndex(),w.pages['Corrections'])
                self.assertEqual(p.job['id'],j['id']); self.assertEqual(p.findings.rowCount(),2)
                self.assertTrue(p.commit.isEnabled()); p.proposal.setChecked(False); self.assertFalse(p.commit.isEnabled())
                p.proposal.setChecked(True); p.proposed.setText('2026-12-10'); self.assertFalse(p.commit.isEnabled())
                p.proposed.setText('2026-12-12'); self.assertTrue(p.commit.isEnabled())
                w.agent_setup.standard.setChecked(True); w.agent_setup.apply(); self.assertEqual(w.settings.value('agent_mode'),'standard')
                w.settings.remove('agent_mode'); w.settings.remove('onboarding_complete')
            finally: w.close()

    def test_knowledge_profile_navigation(self):
        from docarchwizard.ui import MainWindow
        from docarchwizard.store import Ledger
        with tempfile.TemporaryDirectory() as tmp:
            w=MainWindow(Ledger(tmp))
            try:
                w.navigate('Agent Studio'); w.agent_tabs.setCurrentIndex(1)
                self.assertEqual(w.agent_tabs.currentWidget(),w.knowledge_panel)
                w.knowledge_panel.new(); self.assertEqual(w.knowledge_panel.fields.count(),0)
            finally: w.close()

    def test_suite_menu_toolbar_and_theme(self):
        from docarchwizard.ui import MainWindow
        from docarchwizard.store import Ledger
        from PySide6.QtWidgets import QToolBar
        from PySide6.QtGui import QPalette, QColor
        with tempfile.TemporaryDirectory() as tmp:
            w=MainWindow(Ledger(tmp))
            try:
                toolbar=w.findChild(QToolBar,'applicationMenuToolbar')
                self.assertIsNotNone(toolbar)
                self.assertEqual([button.text() for button,_ in w.menu_buttons],['File','Edit','Help'])
                for button,_ in w.menu_buttons:
                    self.assertFalse(button.icon().isNull())
                    self.assertTrue(button.menu().actions())
                for theme,expected in [('Dark','#1b293d'),('Light','#ffffff')]:
                    w.theme.setCurrentText(theme); w.apply_preferences()
                    self.assertEqual(w.palette().color(QPalette.ColorRole.Base),QColor(expected))
                    self.assertIn('QTabBar::tab:selected',w.styleSheet())
                    self.assertIn('QTabWidget::pane',w.styleSheet())
                w.navigate('Agent Studio'); self.assertEqual(w.tabs.currentIndex(),w.pages['Agent Studio'])
            finally: w.close()

    def test_central_agent_workspace(self):
        from docarchwizard.ui import MainWindow
        from docarchwizard.store import Ledger
        with tempfile.TemporaryDirectory() as tmp:
            w=MainWindow(Ledger(tmp))
            try:
                w.navigate('QA/QC Pipeline'); w.workspace_tabs.setCurrentIndex(1)
                self.assertEqual(w.tabs.currentIndex(),w.pages['The DocArchWizard']); self.assertTrue(w.nav.isHidden())
                self.assertIs(w.agent_tabs.widget(2),w.agent_chat.runtime_settings)
                w.agent_chat.compose('Load demos and run QA'); self.assertEqual(w.agent_chat.entry.toPlainText(),'Load demos and run QA')
                w.workspace_tabs.setCurrentIndex(0); self.assertEqual(w.tabs.currentIndex(),w.pages['QA/QC Pipeline'])
                w.workspace_tabs.setCurrentIndex(2); self.assertEqual(w.tabs.currentIndex(),w.pages['Agent Studio'])
                w.workspace_tabs.setCurrentIndex(3); self.assertEqual(w.tabs.currentIndex(),w.pages['Settings'])
            finally: w.close()

    def test_chat_keyboard_and_full_theme(self):
        from PySide6.QtTest import QTest
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QColor, QPalette
        from docarchwizard.ui import MainWindow
        from docarchwizard.store import Ledger
        from docarchwizard.theme import appearance
        with tempfile.TemporaryDirectory() as tmp:
            w=MainWindow(Ledger(tmp))
            try:
                w.navigate('The DocArchWizard'); chat=w.agent_chat
                chat.enable.setChecked(False)
                chat.entry.enter_sends=True
                chat.entry.setPlainText('First line')
                QTest.keyClick(chat.entry,Qt.Key.Key_Return,Qt.KeyboardModifier.ShiftModifier)
                self.assertIn('\n',chat.entry.toPlainText())
                QTest.keyClick(chat.entry,Qt.Key.Key_Return)
                self.assertEqual(chat.entry.toPlainText(),'')
                self.assertEqual(len(chat.history.messages(chat.session)),1)
                QTest.keyClick(chat.entry,Qt.Key.Key_Return)
                self.assertEqual(len(chat.history.messages(chat.session)),1)
                for name in ('Midnight Indigo','Forest Emerald','Light Platinum'):
                    w.theme.setCurrentText(name); w.accent.setCurrentText('Theme default'); w.apply_preferences()
                    t=appearance(name)
                    self.assertEqual(w.palette().color(QPalette.ColorRole.Base),QColor(t.panel))
                    self.assertEqual(chat.theme_tokens,t)
                    self.assertEqual(w.qa_panel.canvas.theme_tokens,t)
                    self.assertIn(t.bg,w.styleSheet())
                w.reset_preferences()
            finally: w.close()

    def test_animated_canvases_render_all_routes(self):
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QPixmap
        from docarchwizard.intake_ui import PipelineCanvas
        from docarchwizard.workflow_ui import ScannerCanvas
        from docarchwizard.theme import appearance
        for canvas_type in (PipelineCanvas, ScannerCanvas):
            canvas = canvas_type()
            try:
                canvas.resize(640, 260)
                for theme in ('Light', 'Dark'):
                    canvas.theme_tokens = appearance(theme)
                    for route in ('incoming', 'registered', 'review'):
                        canvas.route = route
                        for position in (None, 0.0, 0.5, 1.0):
                            with self.subTest(canvas=canvas_type.__name__, theme=theme, route=route, position=position):
                                canvas.position = position
                                pixmap = QPixmap(canvas.size())
                                pixmap.fill(Qt.GlobalColor.transparent)
                                canvas.render(pixmap)
                                self.assertFalse(pixmap.isNull())
            finally:
                canvas.close()

    def test_pipeline_history_and_shared_agent_status(self):
        from unittest.mock import patch
        from docarchwizard.ui import MainWindow
        from docarchwizard.store import Ledger
        with tempfile.TemporaryDirectory() as tmp:
            w=MainWindow(Ledger(tmp))
            try:
                for _ in range(2):
                    aid=w.agent_chat.gateway.propose({'tool':'load_and_audit_demos'})
                    w.agent_chat.gateway.execute(aid,'reviewer',confirmed=True); w.refresh_workflows()
                self.assertEqual(w.qa_panel.results.rowCount(),8)
                self.assertEqual(w.qa_panel.canvas.counts,(0,2,6))
                w.qa_panel.history_filter.setCurrentIndex(w.qa_panel.history_filter.findData('registered'))
                self.assertEqual(w.qa_panel.results.rowCount(),2)
                w.settings.setValue('agent_mode','intelligent')
                with patch.object(w.agent_chat.runtime,'ready',return_value=True):
                    w.agent_chat.enable.setChecked(True); w.refresh_agent_status()
                    self.assertIn('AI available',w.qa_panel.canvas.agent_status)
                    self.assertIn('deterministic QA/QC',w.qa_panel.canvas.agent_status)
                    w.qa_panel.results.selectRow(0); w.qa_panel.discuss_selected()
                    self.assertEqual(w.tabs.currentIndex(),w.pages['The DocArchWizard'])
                    self.assertTrue(w.agent_chat.context.endswith(': *'))
                w.agent_chat.enable.setChecked(False); w.refresh_agent_status()
                self.assertIn('AI disabled',w.qa_panel.canvas.agent_status)
            finally: w.close()

    def test_agent_host_controls_and_navigation(self):
        from PySide6.QtWidgets import QPushButton
        from docarchwizard.ui import MainWindow
        from docarchwizard.store import Ledger
        import json
        with tempfile.TemporaryDirectory() as tmp:
            w=MainWindow(Ledger(tmp))
            try:
                w.navigate('The DocArchWizard'); chat=w.agent_chat
                chat.enable.setChecked(False)
                chat.compose('Open QA/QC pipeline'); chat.send()
                last=chat.history.messages(chat.session)[-1]
                self.assertEqual(json.loads(last['links'])[0]['key'],'qa')
                button=next(b for b in chat.conversation.findChildren(QPushButton) if b.text()=='Open QA/QC Pipeline')
                button.click(); self.assertEqual(w.tabs.currentIndex(),w.pages['QA/QC Pipeline'])
                w.navigate('The DocArchWizard')
                chat.compose('Load demos and run QA'); chat.send()
                self.assertIsNotNone(chat.pending_actions.currentData())
                self.assertEqual(w.workflows.jobs(),[])
                self.assertTrue(any(b.text()=='Review authorization' for b in chat.conversation.findChildren(QPushButton)))
                chat.new_context(); self.assertIsNone(chat.pending_actions.currentData())
                job=w.workflows.audit(w.workflows.acquire('transcription error',historical=True)['id'])
                chat.compose('Analyze saved audit findings'); chat.send()
                links=json.loads(chat.history.messages(chat.session)[-1]['links'])
                target=next(item for item in links if item['key']=='saved_audit')
                chat.follow_link(target)
                self.assertEqual(w.tabs.currentIndex(),w.pages['Audit History'])
                self.assertEqual(w.selected_id(),job['audit_id'])
                chat.receive('I have requested authorization for this action.','test-model')
                self.assertIn('without a verified host receipt',chat.history.messages(chat.session)[-1]['message'])
                self.assertIsNone(chat.pending_actions.currentData())
            finally: w.close()
