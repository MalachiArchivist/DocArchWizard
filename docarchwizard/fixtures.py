"""Fictional data only. No real regulatory or laboratory identifiers."""
from .engine import Evidence, MockOrders, compare

ORDERS = {'DEMO-1001': {'sample_id': 'SYN-A001', 'collection_date': '2026-12-11'},
          'DEMO-1002': {'sample_id': 'SYN-B002', 'collection_date': '2026-12-12'}}
CASES = {
    'Clean comparison': (['DEMO-1001'], 'DEMO-1001', 'SYN-A001', '2026-12-11', False, False),
    'Wrong order': (['DEMO-1002'], 'DEMO-1001', 'SYN-A001', '2026-12-11', False, False),
    'Ambiguous label': (['DEMO-1001','DEMO-1002'], '', 'SYN-A001', '2026-12-11', False, False),
    'Wrong sample': (['DEMO-1001'], 'DEMO-1001', 'SYN-X999', '2026-12-11', False, False),
    'Illegible sample': (['DEMO-1001'], 'DEMO-1001', 'SYN-A00?', '2026-12-11', True, False),
    'Missing date': (['DEMO-1001'], 'DEMO-1001', 'SYN-A001', '', False, False),
    'Unreadable label': ([], '', 'SYN-A001', '2026-12-11', False, True),
}

def fixture_text(name):
    labels, selected, sample, day, uncertain, label_uncertain = CASES[name]
    return ('SYNTHETIC CHAIN OF CUSTODY — NOT A REAL LAB RECORD\n\n'
            f'Label text: {", ".join(labels) or "[illegible]"}\n'
            f'Sample identifier: {sample}\nCollection date: {day or "[blank]"}\n'
            'For prototype testing only. No actual barcode is encoded in this text fixture.\n')

def run_case(name):
    labels, selected, sample, day, uncertain, label_uncertain = CASES[name]
    return compare(labels, selected, {'sample_id': Evidence(sample, uncertain, 'synthetic fixture'),
                   'collection_date': Evidence(day, origin='synthetic fixture')}, MockOrders(ORDERS),
                   label_uncertain=label_uncertain)
