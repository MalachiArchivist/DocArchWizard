"""Local impact measurement foundation; no inference or fabricated savings.

Events must be supplied by qualified workflow instrumentation. Synthetic events
are always excluded from the production report. Labor value is not cash savings.
"""
from contextlib import closing
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

SCHEMA='''CREATE TABLE IF NOT EXISTS impact_events (
 operation_id TEXT PRIMARY KEY, day TEXT NOT NULL, category TEXT NOT NULL,
 baseline_seconds INTEGER NOT NULL, human_seconds INTEGER NOT NULL,
 machine_seconds INTEGER NOT NULL, synthetic INTEGER NOT NULL,
 baseline_version TEXT NOT NULL);'''
CATEGORIES=('intake','qa/qc','administration','oversight')

class ImpactLedger:
    def __init__(self,ledger):
        self.ledger=ledger
        with closing(ledger.connect()) as c,c: c.execute(SCHEMA)

    def record(self, operation_id, day, category, baseline_seconds, human_seconds,
               machine_seconds, baseline_version, *, synthetic):
        if not isinstance(operation_id,str) or not operation_id.strip() or len(operation_id)>200: raise ValueError('Invalid operation ID')
        if not isinstance(baseline_version,str) or not baseline_version.strip(): raise ValueError('Baseline version required')
        if date.fromisoformat(day).isoformat()!=day or category not in CATEGORIES: raise ValueError('Invalid date or category')
        if any(type(n) is not int or not 0<=n<=86400*30 for n in (baseline_seconds,human_seconds,machine_seconds)) or type(synthetic) is not bool: raise ValueError('Invalid durations or provenance')
        if category=='oversight' and baseline_seconds: raise ValueError('Oversight cannot claim baseline savings')
        values=(operation_id,day,category,baseline_seconds,human_seconds,machine_seconds,int(synthetic),baseline_version)
        with closing(self.ledger.connect()) as c,c:
            c.execute('BEGIN IMMEDIATE')
            previous=c.execute('SELECT * FROM impact_events WHERE operation_id=?',(operation_id,)).fetchone()
            if previous:
                if tuple(previous)!=values: raise ValueError('Conflicting operation ID')
                return False
            c.execute('INSERT INTO impact_events VALUES(?,?,?,?,?,?,?,?)',values)
            return True

    def report(self,start,end,*,hourly_cents,software_cents,other_cents=0,synthetic=False):
        if date.fromisoformat(start).isoformat()!=start or date.fromisoformat(end).isoformat()!=end or start>end: raise ValueError('Invalid date range')
        if any(type(n) is not int or n<0 for n in (hourly_cents,software_cents,other_cents)) or type(synthetic) is not bool: raise ValueError('Invalid financial configuration')
        with closing(self.ledger.connect()) as c:
            rows=c.execute('SELECT category,COUNT(*) n,SUM(baseline_seconds) baseline,SUM(human_seconds) human,SUM(machine_seconds) machine FROM impact_events WHERE day BETWEEN ? AND ? AND synthetic=? GROUP BY category',(start,end,int(synthetic))).fetchall()
        totals={key:sum(r[key] for r in rows) for key in ('n','baseline','human','machine')}
        seconds=totals['baseline']-totals['human']
        # Machine wall time is not labor time; report separately.
        recovered=int((Decimal(seconds)*hourly_cents/3600).quantize(Decimal('1'),rounding=ROUND_HALF_UP)) if rows else None
        costs=software_cents+other_cents
        return {'synthetic':synthetic,'period':[start,end],'operations':totals['n'],
                'baseline_seconds':totals['baseline'],'human_seconds':totals['human'],'machine_seconds':totals['machine'],
                'recovered_seconds':seconds if rows else None,'estimated_labor_value_cents':recovered,
                'cost_cents':costs,'estimated_net_value_cents':None if recovered is None else recovered-costs,
                'roi_percent':None if recovered is None or not costs else round((recovered-costs)/costs*100,2),
                'by_category':[dict(r) for r in rows]}
