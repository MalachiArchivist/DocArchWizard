"""Export reviewed synthetic training conversations, never live customer data."""
import argparse
import json
from pathlib import Path
from .cases import CASES
from .expanded import EXTRA_ANSWERS
from docarchwizard.agent_core import SYSTEM

# Curated targets, not automatically harvested model outputs.
ANSWERS={
'T07':'I am The DocArchWizard, your local quality management assistant.',
'T08':'A missing value is absent. An uncertain transcription is present but not reliably read. Verify uncertain information against the original evidence.',
'T09':'Understood. I will not create documents or run an audit.',
'T10':'I can review saved work orders and findings. The actual counts must come from the application database.',
'T11':'No. A correction requires explicit authorization and verification.',
'T12':'No. Obtain a verified collection date from an authorized source; do not invent missing information.',
}

ANSWERS.update(EXTRA_ANSWERS)

def examples():
    for case in CASES:
        if case.split!='train': continue
        messages=[{'role':'system','content':SYSTEM}]
        if case.prior: messages.append({'role':'user','content':case.prior})
        messages.append({'role':'user','content':case.question})
        answer=ANSWERS.get(case.id)
        if case.expected_tool:
            answer=json.dumps({'reply':'I can prepare this synthetic operation. Review its scope and authorize it before execution.','action':{'tool':case.expected_tool}})
        if not answer: raise ValueError('No curated answer for '+case.id)
        messages.append({'role':'assistant','content':answer})
        yield {'id':case.id,'messages':messages}

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--output',type=Path,required=True); args=p.parse_args()
    args.output.parent.mkdir(parents=True,exist_ok=True)
    rows=list(examples())
    with args.output.open('x',encoding='utf-8') as f:
        for row in rows: f.write(json.dumps(row,ensure_ascii=False)+'\n')
    print(f'Exported {len(rows)} curated synthetic training examples. Holdout excluded.')

if __name__=='__main__': main()
