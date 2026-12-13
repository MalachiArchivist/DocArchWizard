import unittest
from docarchwizard.audit_presentation import report_cards

class PresentationTests(unittest.TestCase):
    def test_counts_and_plain_language(self):
        def record(i,state,observed,reference):
            return dict(job_id=str(i),order_id='DEMO-'+str(i),audit_id=i,integrity='verified',state_at_execution='qa review',findings=[dict(field='collection_date',state=state,observed=observed,reference=reference)])
        rows=[record(1,'mismatch','2026-12-12','2026-12-11'),record(2,'missing','',''),record(3,'uncertain','2026-12-12','2026-12-12')]
        rows.append(dict(job_id='4',order_id='DEMO-4',audit_id=4,integrity='verified',state_at_execution='registered',findings=[]))
        rows.append(dict(job_id='5',order_id='DEMO-5',audit_id=5,integrity='unavailable',state_at_execution='registered'))
        r=report_cards(dict(request_id=1,records=rows))
        self.assertEqual((r['total'],r['passed'],r['review'],r['unverified']),(5,1,3,1))
        self.assertEqual(r['findings'][0]['observed'],'Dec 12, 2026'); self.assertEqual(r['findings'][1]['reference'],'Not provided'); self.assertIn('manually',r['findings'][2]['action'])
