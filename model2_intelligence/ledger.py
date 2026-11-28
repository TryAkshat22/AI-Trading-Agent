"""Model 2 ledger analytics. Fixed SELECTs, never creates or updates a database."""
from contextlib import closing
from model2_web.analytics import ro

VERSION = 'model-2-flexible'

def verify(c):
    if [r[0] for r in c.execute('SELECT account_id FROM paper_accounts')] != ['model2-paper']:
        raise ValueError('Not Model 2 account')

def first_fill(path):
    with closing(ro(path)) as c:
        verify(c)
        return c.execute('SELECT MIN(f.execution_session) FROM paper_fills f JOIN paper_orders o ON f.order_id=o.order_id WHERE o.model_version=?',(VERSION,)).fetchone()[0]

def order_stats(path):
    with closing(ro(path)) as c:
        verify(c)
        rows=c.execute('''SELECT o.status, r.rejection_code, EXISTS(SELECT 1 FROM paper_fills f WHERE f.order_id=o.order_id) AS has_fill, COUNT(*) AS n
            FROM paper_orders o LEFT JOIN order_rejections r ON o.order_id=r.order_id
            WHERE o.model_version=? GROUP BY o.status,r.rejection_code,has_fill''',(VERSION,)).fetchall()
    counts=dict(total=0,filled=0,expired=0,other_rejected=0,pending=0,inconsistent=0)
    for status,code,has_fill,n in rows:
        counts['total']+=n
        key=('filled' if status=='FILLED' and has_fill and not code else 'expired' if status=='REJECTED' and not has_fill and code=='EXECUTION_WINDOW_EXPIRED' else 'other_rejected' if status=='REJECTED' and not has_fill and code else 'pending' if status=='PENDING' and not has_fill and not code else 'inconsistent')
        counts[key]+=n
    resolved=counts['filled']+counts['expired']+counts['other_rejected']
    counts.update(resolved=resolved,fill_rate=counts['filled']/resolved if resolved and not counts['inconsistent'] else None,expiration_rate=counts['expired']/resolved if resolved and not counts['inconsistent'] else None,
                  note='All Model 2 orders in ledger; rates use resolved orders only, excluding pending; inconsistent records suppress rates. No counterfactual P/L implied.')
    return counts

def decision_runs(path,limit=20):
    with closing(ro(path)) as c:
        verify(c)
        rows=c.execute('''SELECT decision_session,status,orders_created,failed_tickers,finished_at_utc FROM model2_decision_runs WHERE model_version=? ORDER BY decision_session DESC LIMIT ?''',(VERSION,limit)).fetchall()
        return [dict(r) for r in rows]
