"""Development raster reconciliation. Never reads evaluator keys or writes LIMS."""
import json
import re
from pathlib import Path
from time import monotonic
from .document_scan import scan, Word, region
from .engine import Audit, Finding, State
from .order_audit import audit_order


def reconcile(scans, reference):
    findings=[]; fields={}; samples=[]; order=''; profile=None
    def flag(key,value,reason,page=1):
        findings.append(Finding(key,str(value),'',State.UNCERTAIN,reason,'OCR original',page))
    all_pages=[p for s in scans for p in s['pages']]
    if not all_pages: raise ValueError('No scanned pages')
    for i,p in enumerate(all_pages,1):
        header=region([Word(**w) for w in p['words']],(32/850,90/1100,818/850,115/1100))
        match=re.fullmatch(r'(SYN-[0-9A-F]{16}) Page ([0-9]+) of ([0-9]+)',header['value'])
        if not match or (header['confidence'] or 0)<80 or int(match[2])!=i or int(match[3])!=len(all_pages) or not p['profile'] or (i>1 and (match[1]!=order or p['profile']!=profile)):
            return Audit('',(Finding('identity',header['value'],'',State.BLOCKED,'Uncertain identity, profile or page sequence','OCR original',i),),'raster-demo-1')
        order=match[1]; profile=p['profile']
        for key,cell in p['fields'].items():
            if key=='order_id': continue
            value=cell['value']; score=cell['confidence'] or 0
            if i>1 and fields.get(key)!=value: flag(key,value,'Repeated header differs between pages',i)
            if i==1: fields[key]=value
            if score<85: flag(key,value,'Blank or low-confidence OCR; inspect original',i)
        for row in p['samples']:
            values={k:v['value'] for k,v in row.items()}
            raw=values.pop('analyses',''); parts=re.split(r'\[\s*[xX]\s*\]',raw)
            values['analyses']=[x.strip() for x in parts[1:] if x.strip()]
            if parts[0].strip() or not values['analyses']: flag('analyses',raw,'Unrecognized analysis checkbox text',i)
            for k,v in row.items():
                if (v['confidence'] or 0)<85: flag(k,v['value'],'Blank or low-confidence sample cell',i)
            samples.append(values)
    if not fields.get('signature'): flag('signature','','Sampler signature absent or unreadable')
    if fields.get('regulatory') not in ('Yes','No') or bool(fields.get('regulatory_id'))!=(fields.get('regulatory')=='Yes'):
        flag('regulatory',fields.get('regulatory'),'Regulatory classification conflicts with identifier or is unreadable')
    source={'order_id':order,'fields':fields,'samples':samples}
    audit=audit_order(source,lambda key:reference if reference.get('order_id')==key else None)
    # The comparator has no approved real-company profile. Never certify OCR.
    flag('extraction','Unverified','Human verification required; OCR scores are not calibrated probabilities')
    return Audit(order,tuple(findings)+audit.findings,'raster-demo-1')


def run_batch(ledger, folder, executable=None, progress=lambda *args:None):
    folder=Path(folder).resolve(); manifest=json.loads((folder/'manifest.json').read_text(encoding='utf-8'))
    records=manifest['documents']
    if not isinstance(records,list) or not 1<=len(records)<=500 or manifest['count']!=len(records): raise ValueError('Invalid batch manifest')
    seen=set(); results=[]
    for index,record in enumerate(records,1):
        start=monotonic(); order=record.get('order_id','')
        try:
            if not re.fullmatch(r'SYN-[0-9A-F]{16}',order) or order in seen: raise ValueError('Invalid or duplicate manifest identity')
            seen.add(order); scans=[]
            if not 1<=len(record['files'])<=50: raise ValueError('Invalid page count')
            for i,f in enumerate(record['files'],1):
                name=f'{order}-p{i:02}.png'
                if f['name']!=name: raise ValueError('Unexpected document path or format')
                path=folder/'documents'/name
                if path.resolve().parent!=folder/'documents': raise ValueError('Document path escapes batch')
                result=scan(ledger,path,executable)
                if result['digest']!=f['sha256']: raise ValueError('Document differs from manifest')
                scans.append(result)
            # Reference is selected only after OCR independently establishes identity.
            first=scans[0]['pages'][0]; detected=first['fields'].get('order_id',{}).get('value')
            precheck=reconcile(scans,{})
            if detected!=order or precheck.order_id!=order: raise ValueError('OCR identity or page sequence uncertain; reference not opened')
            refpath=folder/'mock_lims'/f'{detected}.json'
            if refpath.resolve().parent!=folder/'mock_lims': raise ValueError('Reference path escapes batch')
            reference=json.loads(refpath.read_text(encoding='utf-8'))
            audit=reconcile(scans,reference)
            if not all(ledger.verify(s['digest']) for s in scans): raise ValueError('Original evidence integrity failure')
            aid=ledger.save(scans[0]['digest'],scans[0]['name'],audit,{'reference':'synthetic mock LIMS','synthetic':True,'raster_pages':scans,'machine_seconds':round(monotonic()-start,3)})
            result={'order_id':order,'audit_id':aid,'state':'review required','findings':sum(f.state!=State.MATCH for f in audit.findings)}
        except Exception as exc:
            result={'order_id':order,'state':'failed','error':str(exc)}
        results.append(result); progress(index,len(records),result)
    return results
