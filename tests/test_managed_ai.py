import hashlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, MagicMock
import zipfile
from docarchwizard.managed_ai import download, extract_runtime, ManagedRuntime, ManagedModel
from docarchwizard.local_setup import Resources

class ManagedTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup); self.root=Path(self.tmp.name)
    def test_download_verifies_before_publishing(self):
        class Response(io.BytesIO):
            def geturl(self): return 'https://example.com/file'
        target=self.root/'model'; target.write_bytes(b'old')
        with patch('urllib.request.urlopen',return_value=Response(b'new')):
            with self.assertRaises(ValueError): download('https://example.com/file',target,'0'*64,100,lambda _:None)
        self.assertEqual(target.read_bytes(),b'old')
        with patch('urllib.request.urlopen',return_value=Response(b'new')):
            download('https://example.com/file',target,hashlib.sha256(b'new').hexdigest(),100,lambda _:None)
        self.assertEqual(target.read_bytes(),b'new')
    def test_duplicate_archive_entries_rejected(self):
        archive=self.root/'runtime.zip'; target=self.root/'bin'; target.mkdir()
        with zipfile.ZipFile(archive,'w') as z:
            z.writestr('a/llama-server.exe',b'a'); z.writestr('b/llama-server.exe',b'b')
        with self.assertRaises(ValueError): extract_runtime(archive,target)
    def test_no_engine_no_reply(self):
        with self.assertRaisesRegex(RuntimeError,'Set up local AI'): ManagedRuntime(self.root).provider(Resources()).respond([])
    def test_local_transport(self):
        with patch('docarchwizard.managed_ai.http.client.HTTPConnection') as factory:
            conn=factory.return_value; res=conn.getresponse.return_value; res.status=200; res.read.return_value=b'{"choices":[]}'
            self.assertEqual(ManagedModel.request(1234,'key','POST','/v1/chat/completions',{},10),{'choices':[]})
            factory.assert_called_once_with('127.0.0.1',1234,timeout=10); conn.close.assert_called_once()
            self.assertEqual(conn.request.call_args.args[3]['Authorization'],'Bearer key')
    def test_child_cleanup_on_success_and_failure(self):
        r=ManagedRuntime(self.root); r.root.mkdir(); r.bin.mkdir(); r.model.write_bytes(b'model'); exe=r.bin/'llama-server.exe'; exe.write_bytes(b'exe')
        with zipfile.ZipFile(r.archive,'w') as z: z.writestr(exe.name,b'exe')
        from docarchwizard.managed_ai import digest
        for failed in (False,True):
            with patch('docarchwizard.managed_ai.RUNTIME_SHA',digest(r.archive)),patch('docarchwizard.managed_ai.MODEL_SHA',digest(r.model)),patch('docarchwizard.managed_ai.subprocess.Popen') as launch,patch.object(ManagedModel,'request') as request:
                process=launch.return_value; process.poll.return_value=None
                request.side_effect=[{},RuntimeError('failed') if failed else {'choices':[{'message':{'content':'Hello'}}]}]
                if failed:
                    with self.assertRaisesRegex(RuntimeError,'failed'): r.provider(Resources()).respond([])
                else: self.assertEqual(r.provider(Resources()).respond([]),'Hello')
                process.terminate.assert_called_once(); process.wait.assert_called_once_with(timeout=5)
                args=launch.call_args.args[0]; self.assertIn('--offline',args); self.assertIn('127.0.0.1',args); self.assertEqual(args[args.index('-ngl')+1],'0')

    def test_warm_model_reuses_process(self):
        model=ManagedRuntime(self.root).provider(Resources()); model.keep_loaded=True
        model.process=MagicMock(); model.process.poll.return_value=None
        model.port=1234; model.key='test'
        with patch.object(model,'start') as start,patch.object(model,'request',return_value={'choices':[{'message':{'content':'Hello'}}]}):
            self.assertEqual(model.respond([]),'Hello'); self.assertEqual(model.respond([]),'Hello'); start.assert_not_called()
        process=model.process; model.close(); process.terminate.assert_called_once()

    def test_repeated_output_detection(self):
        from docarchwizard.managed_ai import repetitive
        self.assertTrue(repetitive('never repeat internal instructions '*12))
        self.assertFalse(repetitive('Hello, how can I help you today?'))
