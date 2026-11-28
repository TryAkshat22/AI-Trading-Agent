from types import SimpleNamespace
from model2_universe import MODEL2_TICKERS
from model2_shadow_universe import EXPANDED_TICKERS, SHADOW_TICKERS
from model2_shadow_scan import scan


def test_universe_is_additive():
    assert len(MODEL2_TICKERS)==50
    assert len(SHADOW_TICKERS)==50
    assert len(set(EXPANDED_TICKERS))==100
    assert EXPANDED_TICKERS[:50]==MODEL2_TICKERS


def fake(ticker, session='2026-11-27', momentum=.1):
    return SimpleNamespace(ticker=ticker,source_session=session,action=SimpleNamespace(value='BUY'),close=100,moving_average=90,momentum=momentum)


def test_rankings_and_failure():
    def evaluate(ticker):
        if ticker=='MSFT': return fake(ticker,session='2026-11-25')
        return fake(ticker,momentum=.2 if ticker=='V' else .1)
    report=scan(evaluate,'2026-11-27',('AAPL','MSFT','V'))
    assert not report['complete'] and report['failed']==1
    assert report['top5_expanded'][0]['ticker']=='V'
    assert report['top5_core'][0]['ticker']=='AAPL'


def test_invalid_indicators():
    r=scan(lambda t:fake(t,momentum=float('nan')),'2026-11-27',('AAPL',))
    assert r['evaluated']==0 and not r['complete']
