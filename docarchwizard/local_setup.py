"""Local inference discovery and conservative CPU-first resource settings."""
import http.client
import json
import os
import sys
from dataclasses import dataclass

@dataclass(frozen=True)
class Resources:
    threads: int = 2
    context: int = 2048
    gpu: bool = False
    def __post_init__(self):
        if type(self.threads) is not int or not 1 <= self.threads <= 32:
            raise ValueError('CPU threads must be between 1 and 32.')
        if self.context not in (2048, 4096, 8192):
            raise ValueError('Unsupported context size.')
        if type(self.gpu) is not bool:
            raise ValueError('GPU preference must be boolean.')
    def options(self):
        result = {'num_thread': self.threads, 'num_ctx': self.context,
                  'num_predict': 384, 'temperature': 0.1}
        if not self.gpu:
            result['num_gpu'] = 0
        return result

def physical_ram():
    """Return bytes or None if detection is unavailable."""
    try:
        if sys.platform == 'win32':
            import ctypes
            class MemoryStatus(ctypes.Structure):
                _fields_ = [('length',ctypes.c_ulong),('load',ctypes.c_ulong)] + [
                    (name,ctypes.c_ulonglong) for name in ('total','available','page_total','page_available','virtual_total','virtual_available','extended')]
            status = MemoryStatus(); status.length = ctypes.sizeof(status)
            return status.total if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)) else None
        return os.sysconf('SC_PHYS_PAGES') * os.sysconf('SC_PAGE_SIZE')
    except (AttributeError, OSError, ValueError):
        return None

def preset(ram, cores):
    """Conservative starting settings, not an inference memory guarantee."""
    gib = (ram or 0) / (1024 ** 3)
    return Resources(min(4 if gib >= 16 else 2, max(1, (cores or 2)//2)),
                     4096 if gib >= 16 else 2048, False)

def installed_models(port=11434):
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError('Invalid local port.')
    conn = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
    try:
        conn.request('GET','/api/tags')
        res = conn.getresponse()
        if res.status != 200:
            raise RuntimeError(f'Local model discovery failed (HTTP {res.status}).')
        raw = res.read(262145)
        if len(raw)>262144: raise ValueError('Model list exceeds limit.')
        payload=json.loads(raw)
        from .agent_core import AgentConfig
        result=[]
        for item in payload.get('models',[])[:100]:
            if not isinstance(item,dict): continue
            name=item.get('name','')
            # Only locally resident models; never select explicit cloud tags.
            if not isinstance(name,str) or 'cloud' in name.lower() or item.get('remote_host'): continue
            try: AgentConfig(name,port)
            except ValueError: continue
            result.append(name)
        return sorted(set(result))
    finally: conn.close()


def performance_preset(ram,cores,mode):
    """CPU-only presets for the currently verified runtime. No hard memory cap."""
    gib=(ram or 0)/(1024**3); cores=max(1,cores or 2)
    if mode=='Eco': return Resources(min(2,cores),2048,False)
    if mode=='Performance': return Resources(min(12,max(1,cores//2)),8192 if gib>=16 else 2048,False)
    return Resources(min(6 if gib>=16 else 2,max(1,cores//2)),4096 if gib>=16 else 2048,False)
