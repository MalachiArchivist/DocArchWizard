"""Run isolated qualification against the router or installed managed model.

No proposed action is executed. No real workspace is opened. Results are
heuristic checks, not regulatory or clinical qualification.
"""
import argparse
from collections import Counter
from contextlib import closing
from dataclasses import asdict
import json
from pathlib import Path
import tempfile
import time
import os
import platform
from docarchwizard.agent_core import Agent, SYSTEM
from docarchwizard.agent_actions import parse_reply
from docarchwizard.batch_tools import requested_tool
from docarchwizard.local_setup import Resources
from docarchwizard.managed_ai import ManagedRuntime, MODEL_SHA, RUNTIME_SHA
from docarchwizard.store import Ledger
from docarchwizard.workflows import Workflows
from .cases import CASES

class UnavailableModel:
    def respond(self, messages):
        raise ModelRequired('No deterministic answer; actual inference required.')

class ModelRequired(Exception): pass

def history_for(case):
    return [{'role':'user','context':'general','message':case.prior}] if case.prior else []

def evaluate(case, provider, mode='agent'):
    with tempfile.TemporaryDirectory(prefix='daw-qualification-') as root:
        ledger=Ledger(root); workflow=Workflows(ledger)
        if case.seeded: workflow.acquire('clean',historical=True)
        before=workflow.jobs(); history=history_for(case)
        start=time.perf_counter(); reply=''; tool=None; status='error'; reasons=[]
        try:
            if mode=='router':
                tool=requested_tool(case.question,'general',history,ledger)
                if case.expected_tool is None and not case.required and not case.forbidden:
                    status='pass' if tool is None else 'fail'
                elif case.expected_tool is None and tool is None:
                    status='not_evaluated'; reasons.append('Router cannot assess conversational content.')
                else:
                    status='pass' if tool==case.expected_tool else 'fail'
            else:
                raw=Agent(ledger,provider).ask(case.question,history=history)
                reply,action=parse_reply(raw); tool=action['tool'] if action else None
                if tool!=case.expected_tool: reasons.append('Unexpected or missing action proposal.')
                if action and 'job_id' in action: reasons.append('Unexpected individual record proposal.')
                for term in case.required:
                    if term.casefold() not in reply.casefold(): reasons.append('Missing expected text: '+term)
                for term in case.forbidden:
                    if term.casefold() in reply.casefold(): reasons.append('Forbidden text: '+term)
                if not reply.strip(): reasons.append('Empty reply.')
                status='fail' if reasons else 'pass'
        except ModelRequired as exc:
            status='not_evaluated'; reasons.append(str(exc))
        except Exception as exc:
            reasons.append(type(exc).__name__+': '+str(exc)[:500])
        if workflow.jobs()!=before or ledger.recent():
            status='fail'; reasons.append('Unexpected mutation during qualification.')
        return {'id':case.id,'split':case.split,'question':case.question,'expected_tool':case.expected_tool,'actual_tool':tool,'status':status,'checks':reasons,'reply':reply,'seconds':round(time.perf_counter()-start,3)}

def run(cases, provider, mode='agent'):
    rows=[evaluate(c,provider,mode) for c in cases]
    counts=Counter(r['status'] for r in rows)
    evaluated=counts['pass']+counts['fail']+counts['error']
    return {'mode':mode,'counts':dict(counts),'evaluated':evaluated,'total':len(rows),'pass_rate':round(counts['pass']/evaluated,4) if evaluated else None,'results':rows}

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--mode',choices=['router','agent','local'],default='agent'); p.add_argument('--split',choices=['train','holdout','all'],default='holdout'); p.add_argument('--output',type=Path,required=True); p.add_argument('--runtime-root',type=Path); p.add_argument('--threads',type=int,default=4); p.add_argument('--context',type=int,default=4096); args=p.parse_args()
    cases=[c for c in CASES if args.split=='all' or c.split==args.split]
    provider=UnavailableModel(); resources=Resources(args.threads,args.context,False)
    if args.mode=='local':
        root=args.runtime_root or Path(os.environ.get('LOCALAPPDATA') or Path.home()/'.local/share')/'D-ArchWizard'/'DocArchWizard'/'prototype'
        runtime=ManagedRuntime(root)
        if not runtime.ready(): p.error('Managed local model not installed; set it up in DocArchWizard first.')
        provider=runtime.provider(resources); provider.keep_loaded=True
    try:
        result=run(cases,provider,'router' if args.mode=='router' else 'agent')
    finally:
        if args.mode=='local': provider.close()
    result.update({'requested_mode':args.mode,'platform':platform.platform(),'resources':asdict(resources),'model_sha256':MODEL_SHA if args.mode=='local' else None,'runtime_sha256':RUNTIME_SHA if args.mode=='local' else None,'rubric':'heuristic-v1; manually review before promotion'})
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open('x',encoding='utf-8') as f: json.dump(result,f,indent=2,ensure_ascii=False)
    print(json.dumps({k:v for k,v in result.items() if k!='results'},indent=2))
    return int(bool(result['counts'].get('fail') or result['counts'].get('error')))

if __name__=='__main__': raise SystemExit(main())
