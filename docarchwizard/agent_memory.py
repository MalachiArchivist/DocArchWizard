"""Explicitly saved, local advisory notes. Never authoritative validation rules."""
import os
import re
import uuid
from pathlib import Path
from itertools import islice

MAX_NOTE=8192

def folder(root):
    path=Path(root)/'agent_memory'; path.mkdir(exist_ok=True)
    if path.is_symlink() or getattr(path,'is_junction',lambda:False)():
        raise ValueError('Memory folder cannot be a link or junction.')
    return path

def save_note(root,text):
    if not isinstance(text,str) or not text.strip() or len(text.encode('utf-8'))>MAX_NOTE:
        raise ValueError('Enter a nonempty memory note of at most 8192 UTF-8 bytes.')
    path=folder(root)/(uuid.uuid4().hex+'.txt')
    with path.open('x',encoding='utf-8') as f: f.write(text.strip())
    return path

def retrieve(root,question):
    terms=set(re.findall(r'\w{3,}',question.lower()))-{'the','and','what','you','can','with','this','that','for','are','how'}
    if not terms: return []
    matches=[]
    for p in islice(folder(root).iterdir(),1000):
        if p.suffix.lower()!='.txt' or p.is_symlink() or not p.is_file(): continue
        try:
            with p.open('rb') as f: raw=f.read(MAX_NOTE+1)
            if len(raw)>MAX_NOTE: continue
            text=raw.decode('utf-8')
        except (OSError,UnicodeError): continue
        score=len(terms & set(re.findall(r'\w{3,}',text.lower())))
        if score: matches.append((score,p.name,text))
    return [{'source':'advisory memory:'+name,'note':text[:1200]} for _,name,text in sorted(matches,reverse=True)[:3]]
