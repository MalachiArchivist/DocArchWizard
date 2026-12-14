"""Local, read-only document scanning; OCR results are unverified evidence."""
from dataclasses import dataclass, asdict
from pathlib import Path
import csv
import io
import re
import shutil
import subprocess
import tempfile


@dataclass(frozen=True)
class Word:
    text: str
    confidence: float
    box: tuple  # normalized left, top, right, bottom


def parse_tsv(text, width, height):
    result = []
    for row in csv.DictReader(io.StringIO(text), delimiter='\t'):
        if row['level'] != '5' or not row['text'].strip():
            continue
        x,y,w,h = (int(row[k]) for k in ('left','top','width','height'))
        result.append(Word(row['text'].strip(), float(row['conf']),
                           (x/width,y/height,(x+w)/width,(y+h)/height)))
    return result


def ocr(image, executable):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder)/'page.png'
        image.save(path)
        result = subprocess.run([executable,str(path),'stdout','-l','eng','--psm','11','tsv'],
                                capture_output=True, timeout=90, check=True)
    return parse_tsv(result.stdout.decode('utf-8'), *image.size)


def barcode_read(image):
    try:
        import zxingcpp
    except ImportError:
        return None  # unavailable, distinct from no detected codes
    return [{'text': b.text, 'format': str(b.format)} for b in zxingcpp.read_barcodes(image)]


def pages(path):
    from PIL import Image, ImageOps
    path = Path(path)
    if path.suffix.lower() == '.pdf':
        import pypdfium2 as pdfium
        doc = pdfium.PdfDocument(str(path))
        try:
            if len(doc)>50: raise ValueError('PDF exceeds 50 pages')
            for i in range(len(doc)):
                page=doc[i]
                try:
                    w,h=page.get_size(); scale=min(200/72, 4000/max(w,h))
                    bitmap=page.render(scale=scale)
                    try: yield bitmap.to_pil().convert('RGB').copy()
                    finally: bitmap.close()
                finally: page.close()
        finally: doc.close()
    else:
        with Image.open(path) as image:
            if image.width*image.height>30_000_000: raise ValueError('Image exceeds 30 megapixels')
            yield ImageOps.exif_transpose(image).convert('RGB')


def region(words, bounds):
    x,y,r,b=bounds
    selected=[w for w in words if x <= (w.box[0]+w.box[2])/2 < r and y <= (w.box[1]+w.box[3])/2 < b]
    # Sort by approximate text line, then horizontal position.
    selected.sort(key=lambda w:(round(w.box[1]/.012),w.box[0]))
    return {'value':' '.join(w.text for w in selected), 'confidence':min((w.confidence for w in selected),default=None), 'box':bounds}


def synthetic_fields(words):
    """Recognize only the fictional DOC-018 layouts, never infer a real profile."""
    title=region(words,(0,.055,1,.085))['value'].lower()
    from .simulator import PROFILES
    profile=next((p for p in PROFILES if p.replace('-',' ') in title),None)
    if not profile or "fictional laboratory" not in region(words,(0,.025,1,.06))["value"].lower(): return None,{}
    alternate=profile in ('wastewater','private-client')
    keys=['company','project','address','sampler','matrix','regulatory_id','regulatory','email']
    if alternate: keys=keys[1:]+keys[:1]
    fields={}
    for i,key in enumerate(keys):
        x=32+(i%2)*393; y=128+(i//2)*66
        fields[key]=region(words,((x+3)/850,(y+26)/1100,(x+390)/850,(y+62)/1100))
    fields['relinquished']=region(words,(32/850,870/1100,410/850,899/1100))
    fields['signature']=region(words,(420/850,870/1100,818/850,899/1100))
    fields['order_id']=region(words,(32/850,90/1100,818/850,115/1100))
    # Keep exact identity separate from page header; never infer from filename.
    header=fields['order_id']['value']
    match=re.fullmatch(r'(SYN-[0-9A-F]{16}) Page [0-9]+ of [0-9]+',header)
    fields['order_id']['value']=match.group(1) if match else ''
    return profile,fields


def synthetic_rows(words, profile):
    if not profile: return []
    keys=['site','sample_id'] if profile in ('wastewater','private-client') else ['sample_id','site']
    keys+=['collection_date','collection_time','sample_type','analyses']
    rows=[]
    for i in range(5):
        x=32; y=446+i*76; row={}
        for key,width in zip(keys,[130,125,110,65,100,256]):
            row[key]=region(words,(x/850,y/1100,(x+width)/850,(y+76)/1100))
            x+=width
        if any(cell['value'] for cell in row.values()):
            rows.append(row)
    return rows


def scan(ledger, path, executable=None):
    executable=executable or shutil.which('tesseract')
    if not executable: raise RuntimeError('Tesseract OCR is not installed or configured.')
    path=Path(path)
    if path.suffix.lower() not in ('.png','.jpg','.jpeg','.pdf'): raise ValueError('Select PNG, JPEG or PDF.')
    digest=ledger.preserve(path)
    if not ledger.verify(digest): raise ValueError('Preserved document failed verification.')
    # Read only the preserved bytes; preserve the extension for PDF dispatch.
    with tempfile.TemporaryDirectory() as folder:
        copy=Path(folder)/('original'+path.suffix.lower())
        shutil.copyfile(ledger.evidence/digest,copy)
        import hashlib
        if hashlib.sha256(copy.read_bytes()).hexdigest()!=digest: raise ValueError('Evidence copy failed verification.')
        output=[]
        for i,image in enumerate(pages(copy),1):
            words=ocr(image,executable); profile,fields=synthetic_fields(words)
            output.append({'page':i,'words':[asdict(w) for w in words], 'profile':profile,'fields':fields,'samples':synthetic_rows(words,profile),'barcodes':barcode_read(image)})
    return {'digest':digest,'name':path.name,'pages':output,'verified_extraction':False}
