"""Standalone observational scan. No trading DB access, order creation or scheduler changes."""
import argparse
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import tempfile
from model2_shadow_universe import EXPANDED_TICKERS, EXPANDED_GROUPS, SHADOW_TICKERS


def scan(evaluate, expected_session, tickers=EXPANDED_TICKERS):
    rows, failures = [], []
    for ticker in tickers:
        try:
            signal = evaluate(ticker)
            if signal.ticker != ticker or str(signal.source_session) != expected_session:
                raise ValueError('Mismatched ticker/session')
            if signal.action.value not in ('BUY','NO_TRADE'):
                raise ValueError('Unexpected flat-account signal')
            values = [float(signal.close), float(signal.moving_average), float(signal.momentum)]
            if not all(math.isfinite(v) for v in values) or min(values[:2]) <= 0:
                raise ValueError('Invalid indicators')
            rows.append(dict(ticker=ticker, group=EXPANDED_GROUPS[ticker], universe='shadow' if ticker in SHADOW_TICKERS else 'core', raw_close=values[0], adjusted_sma50=values[1], momentum20=values[2], entry_filter_pass=signal.action.value=='BUY'))
        except Exception as exc:
            failures.append(dict(ticker=ticker, error=type(exc).__name__))
    eligible = sorted((r for r in rows if r['entry_filter_pass']),key=lambda r:(-r['momentum20'],r['ticker']))
    core = [r for r in eligible if r['universe']=='core']
    return dict(mode='research_only', session=expected_session, requested=len(tickers), evaluated=len(rows), failed=len(failures), complete=not failures, rows=rows, failures=failures, top5_expanded=eligible[:5], top5_core=core[:5], note='Flat-account entry-filter rankings only; no holdings, sizing, group caps or risk approval applied. Partial scans are not comparable to complete scans.')


def live_scan():
    from services.market_data import YahooFinanceProvider
    from services.data_quality import MarketDataQualityValidator
    from signals.signal_engine import SignalEngine
    import exchange_calendars as xcals
    import pandas as pd
    now = datetime.now(timezone.utc)
    cal = xcals.get_calendar('XNYS')
    # Last completed session, including weekends and shortened days.
    day = pd.Timestamp(now.date())
    session = cal.date_to_session(day, direction='previous')
    if cal.session_close(session) > now:
        session = cal.previous_session(session)
    expected = str(session.date())
    provider, validator, engine = YahooFinanceProvider(), MarketDataQualityValidator(), SignalEngine()
    histories = {}
    def evaluate(ticker):
        data = provider.get_daily_history(ticker, period='1y')
        quality = validator.validate(data, now_utc=now)
        signal = engine.generate(data, quality, has_position=False)
        if quality.safe_to_use and ticker in SHADOW_TICKERS:
            rows = []
            for idx, row in data.data.iterrows():
                day = str(idx.date())
                if day > expected or not cal.is_session(pd.Timestamp(day)): continue
                vals = [float(row[k]) for k in ('Open','High','Low','Close','Adj Close','Volume')]
                if not all(math.isfinite(v) for v in vals) or min(vals[:5])<=0 or vals[5]<0 or not vals[2]<=min(vals[0],vals[3])<=max(vals[0],vals[3])<=vals[1]: continue
                rows.append(dict(zip(('open','high','low','close','adjusted_close','volume'),vals),session_date=day))
            histories[ticker]=rows
        return signal
    report=scan(evaluate, expected)
    report['bars']={t: histories[t] for t in histories if t in {r['ticker'] for r in report['rows']}}
    return report


def save_report(report):
    base = os.environ.get('LOCALAPPDATA')
    if not base:
        raise RuntimeError('LOCALAPPDATA is required for private report storage')
    folder = Path(base)/'PaperTradingAgent'/'shadow_research'
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    dest = folder/f'shadow-{stamp}.json'
    with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=folder,delete=False) as f:
        tmp = Path(f.name)
        json.dump(report,f,indent=2,allow_nan=False)
    tmp.replace(dest)
    return dest


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run',action='store_true',help='Fetch daily data for 100 stocks and save a private research report')
    p.add_argument('--scheduled',action='store_true',help='Run only after a completed trading session on the current Eastern date')
    args=p.parse_args()
    if args.scheduled:
        import exchange_calendars as xcals
        import pandas as pd
        from zoneinfo import ZoneInfo
        now=datetime.now(timezone.utc); day=pd.Timestamp(now.astimezone(ZoneInfo('America/New_York')).date()); cal=xcals.get_calendar('XNYS')
        if not cal.is_session(day) or now < cal.session_close(day):
            print('SKIP: no completed current session'); return 0
        os.environ['MODEL2_WEB_MODE']='local'
        from model2_web.shadow_view import private_reports
        if any(r['session']==str(day.date()) and r['complete'] for r in private_reports()):
            print('SKIP: complete research report already saved'); return 0
        args.run=True
    if not args.run:
        print('Preview: 50 core + 50 shadow stocks. No downloads or writes. Use --run to scan.')
        print(', '.join(SHADOW_TICKERS)); return 0
    report=live_scan()
    print('Session:',report['session'],'Evaluated:',report['evaluated'],'Failed:',report['failed'])
    for key in ('top5_core','top5_expanded'):
        print(key)
        for r in report[key]: print(r['ticker'],r['universe'],f"{r['momentum20']:.2%}")
    print('Private report:',save_report(report))
    if not report['complete']: print('INCOMPLETE: do not treat rankings as full-universe results.')
    return 0 if report['complete'] else 2

if __name__=='__main__':
    raise SystemExit(main())
