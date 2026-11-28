"""Fixed, read-only analytical interface for local UI and MCP.
No caller-provided paths, SQL, commands, or trading operations.
"""
import os
from pathlib import Path
from datetime import datetime, timezone
from decimal import Decimal
import math
import pandas as pd
from model2_web.analytics import CAL
from .ledger import first_fill, order_stats, decision_runs
from model2_web.data import load_local,load_demo,latest
from model2_web.analytics import series,positions,transactions
from model2_universe import MODEL2_GROUPS
from .metrics import risk_metrics,compare
from .benchmark import read_benchmark


class Intelligence:
    def __init__(self, mode='demo', performance_path=None, trading_path=None, benchmark_path=None, benchmark_label=None, annual_rf=None, rf_source=None):
        if os.getenv('MODEL2_PUBLIC_DEMO')=='1' and mode!='demo': raise PermissionError('Public mode forbids private data')
        if mode not in ('demo','local'): raise ValueError('Invalid mode')
        if mode=='local' and not performance_path: raise ValueError('Set MODEL2_PERFORMANCE_DB')
        self.mode=mode; self.path=performance_path if mode=="local" else None; self.trading_path=trading_path if mode=="local" else None
        self.benchmark_path=benchmark_path if mode=="local" else None; self.benchmark_label=benchmark_label if mode=="local" else None; self.annual_rf=annual_rf; self.rf_source=rf_source or ('User-configured assumption (source not supplied)' if annual_rf is not None else None)

    @classmethod
    def from_env(cls):
        if os.getenv('MODEL2_PUBLIC_DEMO')=='1': return cls('demo')
        mode=os.getenv('MODEL2_WEB_MODE','demo'); path=os.getenv('MODEL2_PERFORMANCE_DB')
        trading=os.getenv('PAPER_TRADING_MODEL2_DB_PATH') or (str(Path(path).with_name('trading_agent_model2.db')) if path else None)
        rf=os.getenv('MODEL2_ANNUAL_RF')
        benchmark=os.getenv('MODEL2_BENCHMARK_CSV'); label=os.getenv('MODEL2_BENCHMARK_LABEL')
        if mode=='local' and trading and not benchmark:
            candidate=Path(trading).with_name('model2_spy_benchmark.csv')
            if candidate.is_file(): benchmark=str(candidate); label='SPY adjusted close (Yahoo Finance)'
        return cls(mode,path,trading,benchmark,label,float(rf) if rf is not None else None,os.getenv('MODEL2_RF_SOURCE'))

    def data(self):
        return load_demo() if self.mode=='demo' else load_local(self.path)

    def envelope(self, payload):
        return dict(mode=self.mode,synthetic=self.mode=='demo',generated_at_utc=datetime.now(timezone.utc).isoformat(),**payload)

    def get_portfolio(self):
        row=latest(self.data())
        if row is None: return self.envelope(dict(status='unavailable',reason='No saved valuations'))
        equity=Decimal(str(row['total_equity'])); invested=Decimal(str(row['market_value']))
        if equity<=0 or not equity.is_finite(): raise ValueError('Invalid equity')
        holdings=None; groups=None; reason='Position marks unavailable for this valuation'
        if self.mode=='demo' or self.mode=='local':
            from model2_web.market_view import holdings_for
            if self.mode=='demo': found=holdings_for(self.data(),row)
            else:
                try: found=holdings_for(self.data(),row,self.path,self.trading_path)
                except Exception: found=[]
                if not found and row['source']=='intraday': found=positions(self.path,row)
            if len(found)==int(row['open_positions']) and abs(sum(x['Value'] for x in found)-float(invested))<=0.02:
                holdings=found; groups={}; reason=None
                for x in holdings:
                    group=MODEL2_GROUPS.get(x['Ticker'],'Unclassified')
                    groups[group]=groups.get(group,0)+x['Weight']
        return self.envelope(dict(status='ok',valuation=row, exposure_pct=float(invested/equity*100),holdings=holdings,group_weights_pct=groups,holdings_note=reason,
                                  note='Saved valuation, not a live quote; group weights are percentages of equity'))

    def _closing(self, period):
        if period not in ('1W','1M','3M','YTD','ALL','ACTIVE'): raise ValueError('Closing periods only')
        d=self.data(); row=latest(d)
        if period=='ACTIVE':
            if not row or (self.mode=='local' and not self.trading_path):
                return d,pd.Series(dtype=float,index=pd.DatetimeIndex([]))
            day=min((f['execution_session'] for f in d['fills']),default=None) if self.mode=='demo' else first_fill(self.trading_path)
            if not day: return d,pd.Series(dtype=float,index=pd.DatetimeIndex([]))
            baseline=CAL.previous_session(pd.Timestamp(day)).tz_localize(None)
            full=series(d,'ALL',row['session_date'])
            if baseline not in full.index or pd.isna(full.loc[baseline]):
                return d,pd.Series(dtype=float,index=pd.DatetimeIndex([]))
            return d,full.loc[baseline:]
        return d,series(d,period,row['session_date']) if row else series(d,period,'2000-01-01')

    def get_performance(self, period='ALL'):
        d,s=self._closing(period); obs=s.dropna(); r=risk_metrics(s,self.annual_rf); r['rf_source']=self.rf_source
        sources={x['session_date']:x['source'] for x in d['daily']}
        points=[dict(session_date=str(k.date()),equity=float(v),source=sources[str(k.date())]) for k,v in obs.items()]
        return self.envelope(dict(status='ok' if points else 'unavailable',period=period,metrics=r,points=points[-260:],points_truncated=len(points)>260,
                                  latest_valuation_session=(latest(d) or {}).get('session_date'),note='Closing observations only; metrics cover full selected period, not just returned points. ACTIVE begins at the verified/reconstructed close immediately before first fill; unavailable if that baseline is missing.'))

    def get_risk_metrics(self, period='ALL'):
        d,s=self._closing(period)
        return self.envelope(dict(status='ok' if s.notna().any() else 'unavailable',period=period,metrics=dict(risk_metrics(s,self.annual_rf),rf_source=self.rf_source),note='ACTIVE uses the close immediately before the first fill as baseline.'))

    def benchmark_levels(self):
        if self.mode=='demo':
            d=self.data()['benchmark']; return pd.Series({pd.Timestamp(r['session_date']):r['adjusted_close'] for r in d},dtype=float), 'Synthetic SPY proxy (fictional)'
        if not self.benchmark_path or not self.benchmark_label: return pd.Series(dtype=float),None
        return read_benchmark(self.benchmark_path),self.benchmark_label

    def get_benchmark(self, period='ALL'):
        b,label=self.benchmark_levels()
        if not label: return self.envelope(dict(status='unavailable',reason='No separately labeled benchmark configured'))
        _,s=self._closing(period)
        if s.index.tz is not None: b.index=b.index.tz_localize(s.index.tz)
        result=compare(s,b,self.annual_rf); result['rf_source']=self.rf_source
        return self.envelope(dict(status='ok' if result['common_observations']>=2 else 'unavailable',benchmark=label,metrics=result,note='Fictional benchmark, not actual SPY history' if self.mode=='demo' else 'Adjusted-close series; provider provenance not independently verified'))

    def get_trade_history(self, limit=25):
        if type(limit) is not int or not 1<=limit<=100: raise ValueError('Limit must be 1–100')
        if self.mode=='demo': return self.envelope(dict(status='ok',fills=self.data()['fills'][:limit],note='Fictional example fills; not an engine replay'))
        if not self.trading_path: return self.envelope(dict(status='unavailable',reason='No local trade ledger configured'))
        return self.envelope(dict(status='ok',fills=transactions(self.trading_path,limit=limit),note='Executed fills only; not pending signals'))

    def get_system_health(self):
        d=self.data(); row=latest(d)
        ops=None
        if self.mode=='demo':
            ops={'closing_coverage':{'status':'ok','last_expected_close':row['session_date'] if row else None,'last_recorded_close':row['session_date'] if row else None,'missing_sessions':[]},'note':'Coverage is of the fixed fictional scenario only. Real scheduler and full order ledger are not simulated.'}
        if self.mode=='local' and self.trading_path:
            try:
                from model2_reliability.health import audit, closing_coverage
                ops=audit(self.trading_path)
                ops['closing_coverage']=closing_coverage(d['daily'])
                try: ops['order_statistics']=order_stats(self.trading_path)
                except Exception: ops['order_statistics']={'status':'unavailable'}
            except Exception as exc: ops={'status':'unavailable','reason':type(exc).__name__}
        return self.envelope(dict(status='ok' if row else 'unavailable',latest_valuation=row,daily_count=len(d['daily']),intraday_count=len(d['intraday']),operations=ops,note='Saved record coverage and local outcome logs do not prove scheduler uptime'))

    def get_signals(self):
        if self.mode=='demo': return self.envelope(dict(status='partial',signals=self.data()['signals'],reason='Illustrative synthetic close-based signals; selected candidates are not fills.'))
        if self.mode=='local' and self.trading_path:
            try:
                runs=decision_runs(self.trading_path)
                return self.envelope(dict(status='partial',decision_runs=runs,reason='Decision-run ledger only; individual ticker signals and rankings are not exposed. No strategy scan invoked.'))
            except Exception: pass
        return self.envelope(dict(status='unavailable',reason='Decision records unavailable; individual ticker signals are not exposed. No strategy scan invoked.'))
