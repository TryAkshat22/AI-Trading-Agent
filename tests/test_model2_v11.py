"""Version 1.1 demonstration, chart, and isolation regression tests."""
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import json
import pandas as pd
import pytest
from model2_web.data import load_demo, load_local, latest
from model2_web.analytics import ro, series
from model2_web.market_view import aligned_chart, bars_for, movers, holdings_for, activity
from model2_intelligence.service import Intelligence
from model2_intelligence.benchmark import read_benchmark
from model2_intelligence import usage
from model2_universe import MODEL2_TICKERS, MODEL2_GROUPS
from trading.portfolio import Portfolio


def test_demo_every_close_reconciles():
    d=load_demo(); p=Portfolio(10000); fills=list(reversed(d['fills'])); consumed=0
    bars={t:{r['session_date']:r for r in v} for t,v in d['bars'].items()}
    assert set(bars)==set(MODEL2_TICKERS)
    assert len(d['daily'])>=50 and len(fills)>0
    assert {f['side'] for f in fills}=={'BUY','SELL'}
    for row in d['daily']:
        while consumed<len(fills) and fills[consumed]['execution_session']<=row['session_date']:
            f=fills[consumed]; consumed+=1
            assert f['fill_price']==bars[f['ticker']][f['execution_session']]['open']
            trade=(p.buy if f['side']=='BUY' else p.sell)(f['ticker'],f['quantity'],f['fill_price'],f['fees'])
            assert float(trade.realized_pnl)==pytest.approx(f['realized_pnl'],abs=.01)
        mv=sum(pos.quantity*bars[t][row['session_date']]['close'] for t,pos in p.positions.items())
        assert float(p.cash)==pytest.approx(row['cash'],abs=.01)
        assert float(p.realized_pnl)==pytest.approx(row['realized_pnl'],abs=.01)
        assert mv==pytest.approx(row['market_value'],abs=.01)
        assert float(p.cash)+mv==pytest.approx(row['total_equity'],abs=.01)
        assert len(p.positions)==row['open_positions']
    assert consumed==len(fills)
    for h in d['holdings']:
        assert h['Shares']==p.positions[h['Ticker']].quantity
        assert h['Cost basis']==pytest.approx(float(p.positions[h['Ticker']].average_cost)*h['Shares'])
    assert sum(h['Value'] for h in d['holdings'])==pytest.approx(latest(d)['market_value'])
    assert sum(h['Weight'] for h in d['holdings'])+latest(d)['cash']/latest(d)['total_equity']*100==pytest.approx(100)


def test_demo_bars_and_signal_rules():
    d=load_demo(); held={h['Ticker'] for h in d['holdings']}; selected={}
    assert len(d['signals'])==len(MODEL2_TICKERS)
    for s in d['signals']:
        t=s['Ticker']; f=bars_for(d,t)
        assert (f.low<=f[['open','close']].min(axis=1)).all()
        assert (f.high>=f[['open','close']].max(axis=1)).all()
        assert (f.volume>=0).all()
        sma=f.adjusted_close.iloc[-50:].mean(); mom=f.adjusted_close.iloc[-1]/f.adjusted_close.iloc[-21]-1
        assert s['SMA50']==pytest.approx(sma,abs=.0001)
        assert s['Momentum %']==pytest.approx(mom*100)
        passes=f.adjusted_close.iloc[-1]>sma and mom>0
        assert s['Signal']==(('HOLD' if passes else 'EXIT') if t in held else ('BUY' if passes else 'NO_TRADE'))
        if s['Selected'] and s['Signal']=='BUY':
            g=MODEL2_GROUPS[t]; selected[g]=selected.get(g,0)+1
    assert sum(selected.values())<=5 and max(selected.values(),default=0)<=2


def test_matched_chart_preserves_gaps_and_agrees_with_service():
    idx=pd.date_range('2026-01-05',periods=4)
    a=pd.Series([100,102,None,110],index=idx); b=pd.Series([90,None,91,99],index=idx)
    result=aligned_chart(a,b)
    assert result.iloc[0].tolist()==[0,0]
    assert result.iloc[1:3].isna().all().all()
    assert result.iloc[-1].tolist()==pytest.approx([10,10])
    svc=Intelligence(); d=svc.data(); p=series(d,'ALL',latest(d)['session_date']); benchmark,_=svc.benchmark_levels()
    end=aligned_chart(p,benchmark).dropna().iloc[-1]; m=svc.get_benchmark()['metrics']
    assert end.iloc[0]==pytest.approx(m['portfolio_return']*100)
    assert end.iloc[1]==pytest.approx(m['benchmark_return']*100)


def test_demo_movers_and_fill_turnover():
    d=load_demo(); frames={t:bars_for(d,t) for t in MODEL2_TICKERS}
    for period in ('1D','1W','1M','YTD'):
        rows,a,b=movers(frames,latest(d)['session_date'],period)
        assert len(rows)==50 and a<b
        assert rows[0]['Change %']>=rows[-1]['Change %']
        assert rows[0]['Change %']>0 and rows[-1]['Change %']<0
    out=activity(d['fills']); assert sum(r['Buy capital'] for r in out)>0 and sum(r['Sell proceeds'] for r in out)>0
    assert sum(r['Realized P/L'] for r in out)==pytest.approx(latest(d)['realized_pnl'])
    with pytest.raises(ValueError): bars_for(d,"AAPL' OR 1=1")


def test_public_mode_denies_direct_readers_and_usage(tmp_path,monkeypatch):
    db=tmp_path/'private.db'; db.touch(); csv=tmp_path/'private.csv'; csv.write_text('session_date,adjusted_close\n2026-01-05,123')
    monkeypatch.setenv('MODEL2_PUBLIC_DEMO','1'); monkeypatch.setenv('MODEL2_WEB_MODE','local')
    monkeypatch.setenv('MODEL2_PERFORMANCE_DB',str(db)); monkeypatch.setenv('MODEL2_BENCHMARK_CSV',str(csv))
    monkeypatch.setenv('OPENAI_API_KEY','fake-secret'); monkeypatch.setenv('MODEL2_LLM_MODEL',usage.MODEL)
    for fn,arg in [(load_local,db),(ro,db),(read_benchmark,csv)]:
        with pytest.raises(PermissionError): fn(arg)
    with pytest.raises(PermissionError): Intelligence('local',db)
    for fn in (usage.reserve,usage.summary):
        with pytest.raises(usage.BudgetExceeded): fn(tmp_path/'usage.db')
    assert not (tmp_path/'usage.db').exists()
    service=Intelligence.from_env()
    assert service.path is None and service.trading_path is None and service.benchmark_path is None
    for result in (service.get_portfolio(),service.get_benchmark(),service.get_signals(),service.get_trade_history(),service.get_system_health()):
        assert result['synthetic'] and result['mode']=='demo'
        assert 'fake-secret' not in json.dumps(result)


def test_local_price_validation_and_reconciled_holdings(tmp_path,monkeypatch):
    monkeypatch.setenv('MODEL2_WEB_MODE','local'); monkeypatch.delenv('MODEL2_PUBLIC_DEMO',raising=False)
    p=tmp_path/'model2.db'
    with sqlite3.connect(p) as c:
        c.executescript('''CREATE TABLE paper_accounts(account_id TEXT);
        INSERT INTO paper_accounts VALUES ('model2-paper');
        CREATE TABLE ingestion_runs(run_id TEXT,ticker TEXT,safe_to_use INT,retrieved_at_utc TEXT);
        CREATE TABLE market_bars(id INT,run_id TEXT,ticker TEXT,session_date TEXT,open REAL,high REAL,low REAL,close REAL,adjusted_close REAL,volume REAL);
        CREATE TABLE paper_fills(fill_id TEXT,execution_session TEXT,ticker TEXT,side TEXT,quantity INT,fill_price REAL,fees REAL,realized_pnl REAL,created_at_utc TEXT);
        INSERT INTO paper_fills VALUES ('f','2026-01-05','AAPL','BUY',2,100,0,0,'2026-01-05T15:00:00+00:00');
        ''')
        for i,stamp,safe,price in [(1,'2026-01-05T21:30:00+00:00',1,110),(2,'2026-01-05T20:00:00+00:00',1,999),(3,'2026-01-06T21:30:00+00:00',0,888),(4,'2026-01-06T22:00:00+00:00',1,777)]:
            c.execute('INSERT INTO ingestion_runs VALUES (?,?,?,?)',(str(i),'AAPL',safe,stamp))
            c.execute('INSERT INTO market_bars VALUES (?,?,?,?,?,?,?,?,?,?)',(i,str(i),'AAPL','2026-01-05',price,price+1,price-1,price,price,100))
    before=p.read_bytes()
    f=bars_for({'mode':'local'},'AAPL',p,datetime(2026,1,6,20,tzinfo=timezone.utc)); assert f.loc['2026-01-05','close']==110
    # Remove a later, valid revision from this fixture to test exact reconciliation.
    with sqlite3.connect(p) as c: c.execute("DELETE FROM ingestion_runs WHERE run_id='4'")
    before=p.read_bytes(); row=dict(source='verified close',session_date='2026-01-05',starting_cash=10000,cash=9800,realized_pnl=0,open_positions=1,market_value=220,total_equity=10020)
    h=holdings_for({'mode':'local'},row,None,p)
    assert h[0]['P/L %']==pytest.approx(10)
    assert holdings_for({'mode':'local'},dict(row,market_value=221),None,p)==[]
    assert p.read_bytes()==before


def test_public_streamlit_pages_when_available(monkeypatch):
    pytest.importorskip('streamlit')
    from streamlit.testing.v1 import AppTest
    # Register all environment changes made by the public entrypoint for teardown.
    for key in ('MODEL2_PUBLIC_DEMO','MODEL2_LLM_MODEL','MODEL2_PERFORMANCE_DB','PAPER_TRADING_MODEL2_DB_PATH','MODEL2_BENCHMARK_CSV','MODEL2_BENCHMARK_LABEL','MODEL2_ANNUAL_RF','MODEL2_RF_SOURCE','TRADING_AGENT_DB_PATH','OPENAI_ORG_ID','OPENAI_PROJECT_ID','OPENAI_BASE_URL','OPENAI_ADMIN_KEY','AZURE_OPENAI_API_KEY'):
        monkeypatch.setenv(key,'0')
    monkeypatch.setenv('MODEL2_WEB_MODE','local'); monkeypatch.setenv('MODEL2_PERFORMANCE_DB','missing-private.db')
    monkeypatch.setenv('OPENAI_API_KEY','fake-secret'); monkeypatch.setenv('MODEL2_LLM_MODEL',usage.MODEL)
    app=AppTest.from_file(str(Path(__file__).resolve().parents[1]/'model2_web/public_app.py'),default_timeout=30).run()
    assert not app.exception and not app.error
    for page in ['Portfolio','Markets','Signals','Transactions','Analytics','AI Analyst','System Health']:
        app.sidebar.radio[0].set_value(page).run()
        assert not app.exception and not app.error, page
        assert not any('Market analytics unavailable' in str(w.value) for w in app.warning),page
        if page in ('Portfolio','Markets','Signals','Transactions'):
            assert app.dataframe, page
    assert app.info


def test_public_tree_scan_patterns():
    from scripts.check_public_tree import findings
    assert findings('private.db',b'')
    assert findings('.streamlit/secrets.toml',b'')
    assert findings('example.py',b'sk-proj-'+b'x'*60)
    assert not findings('model2_web/demo.json',b'{"mode":"demo"}')
