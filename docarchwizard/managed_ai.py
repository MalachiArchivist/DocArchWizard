"""Application-managed, pinned Windows CPU inference. No external service required."""
import hashlib
import http.client
import json
import os
from pathlib import Path
import platform
import secrets
import shutil
import socket
import subprocess
import tempfile
import time
import threading
import re
import urllib.request
import zipfile

RUNTIME_URL = 'https://github.com/ggml-org/llama.cpp/releases/download/b13071/llama-b13071-bin-win-cpu-x64.zip'
RUNTIME_SHA = '4068644568c0bbb3c108a3e7ae07914f3a85a059f55c7022537c7817883c42a9'
MODEL_NAME = 'Qwen2.5-1.5B-Instruct-Q4_K_M'
MODEL_URL = 'https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/qwen2.5-1.5b-instruct-q4_k_m.gguf'
MODEL_SHA = '6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e'


def digest(path):
    with open(path, 'rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def download(url, dest, expected, limit, progress):
    dest = Path(dest)
    with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as out:
        tmp = Path(out.name)
        try:
            h = hashlib.sha256(); count = 0; last = 0
            with urllib.request.urlopen(url, timeout=45) as response:
                if not response.geturl().startswith('https://'):
                    raise ValueError('Insecure download redirect.')
                while chunk := response.read(1024 * 1024):
                    count += len(chunk)
                    if count > limit: raise ValueError('Download exceeds size limit.')
                    h.update(chunk); out.write(chunk)
                    if count-last >= 16*1024*1024:
                        progress(f'Downloading {dest.name}: {count//(1024*1024)} MiB'); last=count
            if h.hexdigest() != expected: raise ValueError('Download SHA-256 mismatch; nothing installed.')
            out.close(); os.replace(tmp, dest)
        finally:
            out.close(); tmp.unlink(missing_ok=True)


def extract_runtime(archive, target):
    """Extract only regular flat runtime files; never trust archive paths."""
    target=Path(target)
    with zipfile.ZipFile(archive) as z:
        files=[i for i in z.infolist() if not i.is_dir()]
        if len(files)>300 or sum(i.file_size for i in files)>1024**3:
            raise ValueError('Unexpected runtime archive size.')
        names=set()
        for i in files:
            name=Path(i.filename.replace('\\','/')).name
            if not name or name in ('.','..') or ':' in name or name.lower() in names or (i.external_attr>>16)&0o170000==0o120000:
                raise ValueError('Unsafe runtime archive entry.')
            names.add(name.lower())
            with z.open(i) as src, (target/name).open('xb') as dst: shutil.copyfileobj(src,dst)
        if not any((target/n).is_file() for n in ('llama-server.exe','llama.exe')):
            raise ValueError('Inference executable missing from release.')


class ManagedRuntime:
    def __init__(self, root):
        self.root=Path(root)/'local-ai-b13071'; self.archive=self.root/'runtime.zip'; self.model=self.root/'model.gguf'; self.bin=self.root/'bin'
    def executable(self):
        for name in ('llama-server.exe','llama.exe'):
            p=self.bin/name
            if p.is_file(): return p
        raise RuntimeError('Local engine is not installed. Click Set up local AI.')
    def ready(self):
        return self.model.is_file() and self.archive.is_file() and any((self.bin/n).is_file() for n in ('llama-server.exe','llama.exe'))
    def install(self, progress=lambda text: None):
        if platform.system()!='Windows' or platform.machine().lower() not in ('amd64','x86_64'):
            raise RuntimeError('This development runtime supports Windows x64 only.')
        self.root.mkdir(parents=True,exist_ok=True)
        if shutil.disk_usage(self.root).free < 2*1024**3 and not self.ready(): raise RuntimeError('At least 2 GiB free disk space is needed.')
        for path,url,sha,limit in ((self.archive,RUNTIME_URL,RUNTIME_SHA,512*1024**2),(self.model,MODEL_URL,MODEL_SHA,2*1024**3)):
            if not path.is_file() or digest(path)!=sha:
                progress('Downloading '+path.name); download(url,path,sha,limit,progress)
        progress('Installing verified local engine…')
        with tempfile.TemporaryDirectory(dir=self.root) as tmp:
            stage=Path(tmp)/'bin'; stage.mkdir(); extract_runtime(self.archive,stage)
            if self.bin.exists(): shutil.rmtree(self.bin)
            os.replace(stage,self.bin)
        progress('Local AI installed. Ready for inference.')
    def provider(self, resources): return ManagedModel(self,resources)


class ManagedModel:
    def __init__(self,runtime,resources):
        self.runtime=runtime; self.resources=resources; self.process=None; self.log=None
        self.keep_loaded=False; self.progress=None; self.cancelled=threading.Event()
    def verify(self):
        if not self.runtime.ready(): raise RuntimeError('Click Set up local AI before sending a message.')
        # Verify the pinned artifacts; execute only files extracted from the verified archive.
        if digest(self.runtime.archive)!=RUNTIME_SHA or digest(self.runtime.model)!=MODEL_SHA:
            raise RuntimeError('Local AI integrity check failed. Run setup again.')
        with zipfile.ZipFile(self.runtime.archive) as archive:
            for entry in archive.infolist():
                if entry.is_dir(): continue
                path=self.runtime.bin/Path(entry.filename.replace('\\','/')).name
                with archive.open(entry) as src:
                    if not path.is_file() or digest(path)!=hashlib.file_digest(src,'sha256').hexdigest():
                        raise RuntimeError('Local engine integrity check failed. Run setup again.')
    def start(self):
        self.verify()
        exe=self.runtime.executable()
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0)); port=sock.getsockname()[1]
        key=secrets.token_urlsafe(32)
        args=[str(exe)]+(['serve'] if exe.name=='llama.exe' else [])+['-m',str(self.runtime.model),'--host','127.0.0.1','--port',str(port),'--api-key',key,'--offline','--no-webui','-t',str(self.resources.threads),'-c',str(self.resources.context),'-ngl','0','-np','1']
        env={k:v for k,v in os.environ.items() if not k.startswith(('LLAMA_','HF_','HUGGING_FACE_'))}
        self.port,self.key=port,key
        self.log=tempfile.TemporaryFile()
        try:
            self.process=subprocess.Popen(args,cwd=exe.parent,env=env,stdin=subprocess.DEVNULL,stdout=self.log,stderr=self.log,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            deadline=time.monotonic()+120
            while time.monotonic()<deadline:
                if self.cancelled.is_set(): raise RuntimeError('Generation stopped.')
                if self.process.poll() is not None: raise RuntimeError('Local engine could not start (exit '+str(self.process.returncode)+').')
                try:
                    self.request(port,key,'GET','/v1/models',None,2); return
                except (OSError,RuntimeError): time.sleep(.35)
            raise RuntimeError('Local model startup timed out.')
        except BaseException:
            self.close(); raise
    def close(self):
        process=self.process; self.process=None
        try:
            if process is not None and process.poll() is None:
                process.terminate()
                try: process.wait(timeout=5)
                except subprocess.TimeoutExpired: process.kill(); process.wait()
        finally:
            if self.log is not None: self.log.close(); self.log=None
    def cancel(self):
        self.cancelled.set()
        process=self.process
        if process is not None:
            try: process.terminate()
            except OSError: pass
    def respond(self,messages):
        try:
            if self.cancelled.is_set(): raise RuntimeError('Generation stopped.')
            if self.process is None or self.process.poll() is not None:
                self.close(); self.start()
            body={'messages':messages,'temperature':0.35,'max_tokens':256,'repeat_penalty':1.15,'top_p':0.9,'stream':self.progress is not None}
            if self.progress is None:
                result=self.request(self.port,self.key,'POST','/v1/chat/completions',body,240)
                reply=result['choices'][0]['message']['content']
            else:
                reply=self.stream(body)
            if self.cancelled.is_set(): raise RuntimeError('Generation stopped.')
            if not isinstance(reply,str) or not reply.strip() or len(reply)>16000: raise ValueError('Invalid local model reply.')
            if repetitive(reply): raise ValueError('Model produced repetitive output. Try a shorter question or a new conversation.')
            return reply.strip()
        except BaseException:
            self.close(); raise
        finally:
            if not self.keep_loaded: self.close()
    def stream(self,body):
        conn=http.client.HTTPConnection('127.0.0.1',self.port,timeout=240)
        pieces=[]; total=0; complete=False
        try:
            conn.request('POST','/v1/chat/completions',json.dumps(body).encode(),{'Authorization':'Bearer '+self.key,'Content-Type':'application/json'})
            res=conn.getresponse()
            if res.status!=200: raise RuntimeError(f'Local inference HTTP {res.status}.')
            while True:
                if self.cancelled.is_set(): raise RuntimeError('Generation stopped.')
                line=res.readline(65537); total+=len(line)
                if len(line)>65536 or total>1048576: raise ValueError('Local stream exceeds limit.')
                if not line: break
                if not line.startswith(b'data:'): continue
                payload=line[5:].strip()
                if payload==b'[DONE]': complete=True; break
                event=json.loads(payload); choices=event.get('choices',[])
                if not choices: continue
                delta=choices[0].get('delta',{}).get('content') or ''
                if not isinstance(delta,str): raise ValueError('Invalid stream content.')
                pieces.append(delta); text=''.join(pieces)
                if len(text)>16000 or repetitive(text): raise ValueError('Repetitive or oversized response stopped.')
                # Action envelopes are not previewed or processed until complete.
                if text.lstrip() and not text.lstrip().startswith(('{','`')): self.progress(text)
            if not complete: raise RuntimeError('Incomplete model stream; no operation accepted.')
            return ''.join(pieces)
        finally: conn.close()
    @staticmethod
    def request(port,key,method,path,body,timeout):
        conn=http.client.HTTPConnection('127.0.0.1',port,timeout=timeout)
        try:
            conn.request(method,path,json.dumps(body).encode() if body is not None else None,{'Authorization':'Bearer '+key,'Content-Type':'application/json'})
            res=conn.getresponse(); raw=res.read(262145)
            if res.status!=200: raise RuntimeError(f'Local inference HTTP {res.status}; try a shorter conversation or larger context.')
            if len(raw)>262144: raise ValueError('Local response too large.')
            return json.loads(raw)
        finally: conn.close()


def repetitive(text):
    words=re.findall(r"\w+",text.lower())
    if len(words)<36: return False
    for n in range(3,min(32,len(words)//3)+1):
        if words[-n:]==words[-2*n:-n]==words[-3*n:-2*n]: return True
    return False
