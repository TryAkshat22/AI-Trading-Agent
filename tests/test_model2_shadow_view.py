import pytest
from model2_web.data import load_demo
from model2_web.shadow_view import research, rankings, private_reports, demo_bars
from model2_shadow_universe import SHADOW_TICKERS

def test_public_research(monkeypatch):
    monkeypatch.setenv('MODEL2_PUBLIC_DEMO','1'); monkeypatch.setenv('MODEL2_WEB_MODE','local')
    with pytest.raises(PermissionError): private_reports()
    d=load_demo(); r,h=research(d)
    assert len(r['rows'])==100 and not h and len(d['bars'])==50
    core,expanded=rankings(r)
    assert len(core)==len(expanded)==5 and all(x['universe']=='core' for x in core)
    assert sum(x['momentum20'] for x in expanded)>=sum(x['momentum20'] for x in core)
    assert all(f['ticker'] not in SHADOW_TICKERS for f in d['fills'])
    assert demo_bars(d,'TMUS')==demo_bars(d,'TMUS')
    r['complete']=False; assert rankings(r)==([],[])

def test_local_reports_no_demo_fallback(monkeypatch,tmp_path):
    monkeypatch.delenv('MODEL2_PUBLIC_DEMO',raising=False); monkeypatch.setenv('MODEL2_WEB_MODE','local'); monkeypatch.setenv('LOCALAPPDATA',str(tmp_path))
    assert research({'mode':'local'})==(None,[])

def test_distinct_sessions_and_partial_reports(monkeypatch,tmp_path):
    import json
    from model2_shadow_universe import EXPANDED_TICKERS, SHADOW_TICKERS
    monkeypatch.delenv('MODEL2_PUBLIC_DEMO',raising=False); monkeypatch.setenv('MODEL2_WEB_MODE','local'); monkeypatch.setenv('LOCALAPPDATA',str(tmp_path))
    folder=tmp_path/'PaperTradingAgent'/'shadow_research'; folder.mkdir(parents=True)
    rows=[dict(ticker=t,universe='shadow' if t in SHADOW_TICKERS else 'core',momentum20=.1,entry_filter_pass=True) for t in EXPANDED_TICKERS]
    report=dict(mode='research_only',session='2026-11-27',requested=100,evaluated=100,failed=0,complete=True,rows=rows)
    (folder/'shadow-1.json').write_text(json.dumps(report)); (folder/'shadow-2.json').write_text(json.dumps(report))
    partial={**report,'evaluated':99,'failed':1,'complete':False,'rows':rows[:-1]}
    (folder/'shadow-3.json').write_text(json.dumps(partial))
    assert len(private_reports())==1 and private_reports()[0]['complete']
