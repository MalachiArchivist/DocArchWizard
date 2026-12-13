"""Read-only presentation of verified operation receipts, independent of Qt and AI."""
from datetime import date


def display_value(field, value):
    if value is None or value == '':
        return 'Not provided'
    if field == 'collection_date':
        try:
            d = date.fromisoformat(value)
            return f'{d:%b} {d.day}, {d.year}'
        except (ValueError, TypeError):
            pass
    return str(value)


def report_cards(receipt):
    records = receipt['records']
    verified = [r for r in records if r['integrity'] == 'verified']
    findings = []
    for r in verified:
        for f in r['findings']:
            field, state = f['field'], f['state']
            label = {'collection_date':'collection date','sample_id':'sample identifier','work_order':'work order'}.get(field, field.replace('_',' '))
            title = {'mismatch':'Incorrect','missing':'Missing','uncertain':'Uncertain','blocked':'Blocked','invalid':'Invalid'}.get(state,'Review') + ' ' + label
            action = {'mismatch':'Compare the original evidence with the current record before approving a correction.',
                      'missing':'Obtain verified information before entering a value. Do not guess.',
                      'uncertain':'Inspect the original document manually, even if both displayed values match.',
                      'blocked':'Resolve the identity or validation problem before proceeding.',
                      'invalid':'Verify the original information and applicable rule before correcting.'}.get(state,'Investigate the finding before accepting the record.')
            if state == 'mismatch' and field == 'collection_date':
                action = 'Review the date on the original COC. An evidence-supported date correction may be available in the current correction workspace.'
            findings.append(dict(title=title,state=state,field=field,observed=display_value(field,f['observed']),reference=display_value(field,f['reference']),action=action,audit_id=r['audit_id'],order_id=r['order_id'],job_id=r['job_id']))
    return dict(request_id=receipt['request_id'],total=len(records),passed=sum(not r['findings'] for r in verified),review=sum(bool(r['findings']) for r in verified),unverified=len(records)-len(verified),findings=findings,records=records)
