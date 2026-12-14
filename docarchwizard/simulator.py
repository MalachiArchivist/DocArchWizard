"""Original fictional COC layouts. Never consume production data or live LIMS.

The scan input directory contains images only; reference records and evaluator
keys are separate. The renderer is intentionally independent of extraction.
"""
from copy import deepcopy
from datetime import date, timedelta
from pathlib import Path
from xml.etree.ElementTree import Element, SubElement, tostring
import hashlib
import json
import random
import tempfile
import shutil

PROFILES = {
    'drinking-water': ('Drinking water', 'System / regulatory ID', ('Total Coliform', 'E. coli', 'Nitrate', 'Turbidity')),
    'bacteriological': ('Drinking water', 'Water system ID', ('Total Coliform', 'E. coli', 'HPC')),
    'wastewater': ('Wastewater', 'Facility / permit ID', ('BOD', 'TSS', 'Ammonia', 'pH')),
    'environmental': ('Groundwater', 'Project reference', ('Arsenic', 'Lead', 'Conductivity', 'Sulfate')),
    'private-client': ('Well water', 'Client reference', ('Nitrate', 'Iron', 'Hardness', 'pH')),
}
DIFFICULTIES = ('clean', 'mixed', 'stress')


def make_case(seed, index, profile, difficulty):
    if profile not in PROFILES or difficulty not in DIFFICULTIES:
        raise ValueError('Unknown profile or difficulty')
    rng = random.Random(f'{seed}:{index}:{profile}:{difficulty}')
    matrix, _, tests = PROFILES[profile]
    order = f'SYN-{rng.getrandbits(64):016X}'
    day = (date(2026, 1, 1) + timedelta(days=rng.randrange(365))).isoformat()
    fields = {'company': f'Fictional Water Client {rng.randrange(100,999)}',
              'project': f'Synthetic project {rng.randrange(1000,9999)}',
              'address': f'{rng.randrange(1,999)} Example Way, Test City',
              'sampler': 'Demo Sampler', 'matrix': matrix,
              'regulatory_id': '' if profile == 'private-client' else f'FAKE-{rng.randrange(10000,99999)}_001_002',
              'regulatory': 'No' if profile == 'private-client' else 'Yes',
              'email': 'sample@example.invalid', 'relinquished': day+' 16:30',
              'signature': 'Demo Sampler'}
    rows = [{'sample_id': f'{order[-6:]}-{i+1:02}', 'site': f'Test site {i+1}',
             'collection_date': day, 'collection_time': f'{8+i:02}:{rng.randrange(60):02}',
             'sample_type': 'Grab' if i%2==0 else 'Composite',
             'analyses': rng.sample(tests,rng.randint(1,len(tests)))} for i in range(rng.randint(1, 10 if difficulty=='stress' else 5))]
    source = {'order_id':order,'fields':fields,'samples':rows}
    reference = deepcopy(source)
    issues=[]
    if difficulty != 'clean':
        scenario = index % 7
        if scenario == 1:
            reference['samples'][0]['collection_time']='23:59'; issues.append('reference.collection_time')
        elif scenario == 2:
            fields['signature']=''; issues.append('document.signature.missing')
        elif scenario == 3:
            reference['samples'][0]['analyses']=[]; issues.append('reference.analyses.missing')
        elif scenario == 4:
            fields['regulatory']='No' if fields['regulatory_id'] else 'Yes'; issues.append('document.regulatory.conflict')
        elif scenario == 5:
            reference['samples'].append(deepcopy(reference['samples'][0])); issues.append('reference.sample.duplicate')
        elif scenario == 6:
            reference['fields']['matrix']='Unrelated matrix'; issues.append('reference.matrix')
    return source, reference, issues


def pages(source, profile, difficulty):
    """Return visible SVG pages; no embedded answer metadata or invisible text."""
    matrix, id_label, tests = PROFILES[profile]
    # Variation in labels, order, table column arrangement, and pagination.
    alternate = profile in ('wastewater','private-client')
    headers = [('site','Location'),('sample_id','Sample ID')] if alternate else [('sample_id','Sample ID'),('site','Sampling site')]
    headers += [('collection_date','Collected date'),('collection_time','Time'),('sample_type','Type'),('analyses','Requested analyses')]
    per_page = 5
    rows = source['samples']
    for p,start in enumerate(range(0,len(rows),per_page),1):
        root=Element('svg',{'xmlns':'http://www.w3.org/2000/svg','width':'1700','height':'2200','viewBox':'0 0 850 1100'})
        def rect(x,y,w,h,fill='none',stroke='#25384a'):
            SubElement(root,'rect',dict(x=str(x),y=str(y),width=str(w),height=str(h),fill=fill,stroke=stroke))
        def text(x,y,value,size=12,weight='normal'):
            SubElement(root,'text',{'x':str(x),'y':str(y),'font-family':'sans-serif','font-size':str(size),'font-weight':weight,'fill':'#172533'}).text=str(value)
        rect(0,0,850,1100,'white','none'); rect(32,32,786,83,'#e8edf2')
        text(48,60,'FICTIONAL LABORATORY — TRAINING ONLY',18,'bold')
        text(48,85,profile.replace('-',' ').title()+' | Chain of custody',20,'bold')
        text(48,105,source['order_id']+f'    Page {p} of {(len(rows)+per_page-1)//per_page}',12)
        fields=source['fields']; pairs=[('Client','company'),('Project','project'),('Address','address'),('Sampler','sampler'),('Matrix','matrix'),(id_label,'regulatory_id'),('Regulatory?','regulatory'),('Email','email')]
        if alternate: pairs=pairs[1:]+pairs[:1]
        for i,(label,key) in enumerate(pairs):
            y=128+(i//2)*66; x=32+(i%2)*393
            rect(x,y,393,66); text(x+10,y+19,label,11,'bold'); text(x+10,y+43,fields[key],13)
        y=410; widths=[130,125,110,65,100,256]; x=32
        # widths sum to 786
        for (_,label),w in zip(headers,widths):
            rect(x,y,w,36,'#e8edf2'); text(x+5,y+23,label,11,'bold'); x+=w
        for i,row in enumerate(rows[start:start+per_page]):
            x=32; ry=y+36+i*76
            for (key,_),w in zip(headers,widths):
                rect(x,ry,w,76)
                if key=='analyses':
                    for j,analysis in enumerate(row[key]): text(x+6,ry+16+j*15,'[x] '+analysis,12)
                else: text(x+5,ry+26,row[key],12)
                x+=w
        text(32,865,'Relinquished date / time',12,'bold'); text(32,887,fields['relinquished'],14)
        text(420,865,'Sampler signature',12,'bold'); text(420,887,fields['signature'],14)
        rect(32,900,786,80); text(44,923,'Received by laboratory: __________________   Condition: __________________',12)
        text(32,1020,'Synthetic training specimen. Not valid for laboratory submission.',12,'bold')
        yield tostring(root,encoding='utf-8',xml_declaration=True)


def generate_batch(destination, *, count=20, seed=42, profile='mixed', difficulty='mixed', render=None):
    """Create a new batch atomically. Renderer receives SVG bytes and PNG path.

    Without renderer, produces SVG only; never calls it a raster scan.
    """
    if type(count) is not int or not 1<=count<=500: raise ValueError('Count must be 1–500')
    if type(seed) is not int or not 0<=seed<2**63: raise ValueError('Invalid seed')
    if profile not in ('mixed',*PROFILES) or difficulty not in DIFFICULTIES: raise ValueError('Invalid simulation settings')
    destination=Path(destination); destination.parent.mkdir(parents=True,exist_ok=True)
    if destination.exists(): raise FileExistsError('Choose a new batch directory')
    tmp=Path(tempfile.mkdtemp(prefix='.synthetic-',dir=destination.parent))
    try:
        for name in ('documents','mock_lims','evaluation_keys'): (tmp/name).mkdir()
        manifest=[]
        for i in range(count):
            chosen=list(PROFILES)[i%len(PROFILES)] if profile=='mixed' else profile
            source,ref,issues=make_case(seed,i,chosen,difficulty); order=source['order_id']; files=[]
            for p,svg in enumerate(pages(source,chosen,difficulty),1):
                path=tmp/'documents'/f'{order}-p{p:02}.{"png" if render else "svg"}'
                if render: render(svg,path)
                else: path.write_bytes(svg)
                files.append({'name':path.name,'sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
            (tmp/'mock_lims'/f'{order}.json').write_text(json.dumps(ref,indent=2),encoding='utf-8')
            (tmp/'evaluation_keys'/f'{order}.json').write_text(json.dumps({'source':source,'profile':chosen,'expected_issues':issues},indent=2),encoding='utf-8')
            manifest.append({'order_id':order,'files':files})
        (tmp/'manifest.json').write_text(json.dumps({'schema':1,'seed':seed,'count':count,'documents':manifest},indent=2),encoding='utf-8')
        if destination.exists(): raise FileExistsError('Batch destination already exists')
        tmp.rename(destination)
    finally:
        if tmp.exists(): shutil.rmtree(tmp)
    return destination
