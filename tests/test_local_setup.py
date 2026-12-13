import json
import unittest
from unittest.mock import patch
from docarchwizard.local_setup import Resources,preset,installed_models
from docarchwizard.agent_core import AgentConfig,LocalModel

class LocalSetupTests(unittest.TestCase):
    def test_cpu_preset(self):
        self.assertEqual(preset(8*1024**3,4),Resources(2,2048,False))
        self.assertEqual(preset(None,1).threads,1)
        self.assertEqual(preset(32*1024**3,16).context,4096)
    def test_resources(self):
        for values in [(0,2048,False),(2,100,False),(2,2048,'yes')]:
            with self.assertRaises(ValueError): Resources(*values)
        self.assertEqual(Resources().options()['num_gpu'],0)
        self.assertNotIn('num_gpu',Resources(gpu=True).options())
    def test_discovery(self):
        with patch('docarchwizard.local_setup.http.client.HTTPConnection') as factory:
            conn=factory.return_value; r=conn.getresponse.return_value; r.status=200
            r.read.return_value=json.dumps({'models':[{'name':'tiny:local'},{'name':'x:cloud'},{'name':'remote','remote_host':'external'},{'name':'tiny:local'}]}).encode()
            self.assertEqual(installed_models(),['tiny:local'])
            factory.assert_called_once_with('127.0.0.1',11434,timeout=5)
            conn.close.assert_called_once()
            r.status=302
            with self.assertRaises(RuntimeError): installed_models()
    def test_cpu_options_and_unload(self):
        with patch('docarchwizard.agent_core.http.client.HTTPConnection') as factory:
            c=factory.return_value; r=c.getresponse.return_value; r.status=200; r.read.return_value=b'{"message":{"content":"hello"}}'
            LocalModel(AgentConfig('local')).respond([])
            body=json.loads(c.request.call_args.args[2]); self.assertEqual(body['keep_alive'],0); self.assertEqual(body['options']['num_gpu'],0)
    def test_cloud_rejected(self):
        with self.assertRaises(ValueError): AgentConfig('model:cloud')
