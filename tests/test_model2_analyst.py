import sqlite3
import pytest
from model2_intelligence.analyst import local_route,validate_route,report,OpenAIRouter
from model2_intelligence.ledger import order_stats,first_fill,decision_runs
from model2_intelligence.service import Intelligence

@pytest.fixture
def ledger(tmp_path):
    p=tmp_path/'trades.db'
    with sqlite3.connect(p) as c:
        c.executescript('''CREATE TABLE paper_accounts(account_id TEXT); INSERT INTO paper_accounts VALUES('model2-paper');
        CREATE TABLE paper_orders(order_id TEXT,status TEXT,model_version TEXT); CREATE TABLE paper_fills(order_id TEXT,execution_session TEXT); CREATE TABLE order_rejections(order_id TEXT,rejection_code TEXT);
        INSERT INTO paper_orders VALUES('a','FILLED','model-2-flexible'),('b','REJECTED','model-2-flexible'),('c','PENDING','model-2-flexible'),('d','REJECTED','model-2-flexible'),('e','FILLED','other');
        INSERT INTO paper_fills VALUES('a','2026-01-06'),('e','2026-01-02'); INSERT INTO order_rejections VALUES('b','EXECUTION_WINDOW_EXPIRED'),('d','RISK');
        CREATE TABLE model2_decision_runs(decision_session TEXT,status TEXT,orders_created INT,failed_tickers INT,finished_at_utc TEXT,model_version TEXT);
        INSERT INTO model2_decision_runs VALUES('2026-01-05','COMPLETED',1,0,'2026-01-05T22:00:00Z','model-2-flexible');''')
    return p

def test_order_denominator(ledger):
    before=ledger.read_bytes(); r=order_stats(ledger)
    assert r['total']==4 and r['resolved']==3 and r['pending']==1 and r['expiration_rate']==pytest.approx(1/3)
    assert first_fill(ledger)=='2026-01-06' and len(decision_runs(ledger))==1
    assert ledger.read_bytes()==before

def test_inconsistent_suppresses_rates(ledger):
    with sqlite3.connect(ledger) as c: c.execute("DELETE FROM paper_fills WHERE order_id='a'")
    r=order_stats(ledger); assert r['inconsistent']==1 and r['fill_rate'] is None

def test_active_baseline(ledger,tmp_path):
    p=tmp_path/'perf.db'
    with sqlite3.connect(p) as c:
        c.execute('CREATE TABLE daily_equity_snapshots(account_id TEXT,session_date TEXT,starting_cash TEXT,cash TEXT,market_value TEXT,total_equity TEXT,realized_pnl TEXT,total_return_pct TEXT,open_positions INTEGER,recorded_at_utc TEXT)')
        for d,v in [('2026-01-02','100'),('2026-01-05','100'),('2026-01-06','110'),('2026-01-07','105')]: c.execute('INSERT INTO daily_equity_snapshots VALUES(?,?,?,?,?,?,?,?,?,?)',('model2-paper',d,'100',v,'0',v,'0','0',0,d+'T22:00:00Z'))
    s=Intelligence('local',p,ledger,annual_rf=.04,rf_source='Illustrative assumption')
    m=s.get_performance('ACTIVE')['metrics']; assert m['first_session']=='2026-01-05' and m['period_return']==pytest.approx(.05) and m['n_returns']==2
    assert m['rf_source']=='Illustrative assumption'
    with sqlite3.connect(p) as c: c.execute("DELETE FROM daily_equity_snapshots WHERE session_date='2026-01-05'")
    assert s.get_performance('ACTIVE')['status']=='unavailable'

def test_demo_no_active_or_real_ledger(ledger):
    s=Intelligence('demo',trading_path=ledger)
    assert s.trading_path is None
    assert s.get_performance('ACTIVE')['status']=='ok' and s.get_signals()['synthetic']
    assert s.get_signals()['signals'] and not s.get_signals().get('decision_runs')

def test_followup_and_invalid_route():
    r=local_route('benchmark since inception'); assert local_route('what about active?',r)=={'topics':['benchmark'],'period':'ACTIVE'}
    with pytest.raises(ValueError): validate_route({'topics':['execute'],'period':'ALL'})
    with pytest.raises(ValueError): validate_route({'topics':['portfolio'],'period':'ALL','sql':'DELETE'})
    assert local_route('estimate what would have happened')['topics']==['unsupported']

def test_benchmark_narrative_no_alpha_conflation():
    class Fake:
        mode='local'
        def get_benchmark(self,p): return {'mode':'local','synthetic':False,'status':'ok','benchmark':'SPY','metrics':dict(first_session='2026-09-16',last_session='2026-11-25',portfolio_return=-.01852,benchmark_return=-.04717,excess_return=.028652318306591984,beta=.156,annualized_alpha=None,paired_daily_returns=50)}
    blocks,_=report(Fake(),{'topics':['benchmark'],'period':'ALL'}); t=blocks[0]['text']
    assert 'outperformed' in t and '+2.87 percentage points' in t and 'Jensen alpha Unavailable' in t and 'not total volatility' in t

def test_missing_close_and_order_counts():
    class Fake:
        mode='local'
        def get_system_health(self): return {'mode':'local','synthetic':False,'status':'ok','operations':{'closing_coverage':{'status':'incomplete','last_expected_close':'2026-11-27','last_recorded_close':'2026-11-25','missing_sessions':['2026-11-27']},'order_statistics':{'total':30,'filled':10,'expired':15,'other_rejected':3,'pending':2,'inconsistent':0,'resolved':28,'fill_rate':10/28,'expiration_rate':15/28}}}
    b,e=report(Fake(),{'topics':['health','orders'],'period':'ALL'}); assert len(e)==1 and '2026-11-27' in b[0]['text'] and 'incomplete' in b[0]['text'] and 'Resolved denominator 28' in b[1]['text'] and 'counterfactual' in b[1]['text']

def test_no_demo_fallback_or_unrestricted_calls():
    class Fake:
        mode='local'
        def get_portfolio(self): return {'mode':'demo','synthetic':True,'status':'ok'}
    b,e=report(Fake(),{'topics':['portfolio'],'period':'ALL'}); assert e['get_portfolio']['status']=='unavailable'

def test_provider_schema_and_no_financial_payload(monkeypatch):
    import sys,types,json
    class Responses:
        def create(self,**kwargs):
            assert kwargs['store'] is False and set(json.loads(kwargs['input']))=={'question','previous_route'}
            return types.SimpleNamespace(status='completed',output_text='{"topics":["risk"],"period":"ACTIVE"}')
    monkeypatch.setitem(sys.modules,'openai',types.SimpleNamespace(OpenAI=lambda **kw:types.SimpleNamespace(responses=Responses())))
    monkeypatch.setenv('MODEL2_LLM_MODEL','gpt-5.4-nano')
    monkeypatch.setattr('model2_intelligence.usage.reserve',lambda:1)
    monkeypatch.setattr('model2_intelligence.usage.finish',lambda *a:None)
    assert OpenAIRouter().route('risk since first fill',None)=={'topics':['risk'],'period':'ACTIVE'}
