"""Read-only research display. Public mode never opens local reports."""
import json, math, os, random
from pathlib import Path
from datetime import date
from model2_shadow_universe import EXPANDED_TICKERS, SHADOW_TICKERS, EXPANDED_GROUPS


def private_reports():
    if os.getenv('MODEL2_PUBLIC_DEMO')=='1' or os.getenv('MODEL2_WEB_MODE')!='local':
        raise PermissionError('Private research disabled')
    base=os.getenv('LOCALAPPDATA')
    if not base: return []
    folder=Path(base)/'PaperTradingAgent'/'shadow_research'
    reports={}
    for p in sorted(folder.glob('shadow-*.json'),reverse=True):
        try:
            if p.is_symlink() or p.stat().st_size>20_000_000: continue
            r=json.loads(p.read_text(encoding='utf-8')); day=r['session']
            if date.fromisoformat(day).isoformat()!=day or r['mode']!='research_only': continue
            rows=r['rows']; names=[x['ticker'] for x in rows]
            if r['requested']!=100 or len(names)!=len(set(names)) or not set(names)<=set(EXPANDED_TICKERS): continue
            if r['evaluated']!=len(rows) or r['failed']!=100-len(rows): continue
            if any(not isinstance(x['momentum20'],(float,int)) or not math.isfinite(x['momentum20']) or x['universe']!=('shadow' if x['ticker'] in SHADOW_TICKERS else 'core') for x in rows): continue
            r['complete']=len(rows)==100 and r['failed']==0 and r['complete'] is True
            if day not in reports or (r['complete'] and not reports[day]['complete']): reports[day]=r
        except (OSError,ValueError,TypeError,KeyError,AttributeError): continue
    return sorted(reports.values(),key=lambda r:r['session'])


def demo_bars(data,ticker):
    if ticker not in EXPANDED_TICKERS: raise ValueError('Unknown ticker')
    if ticker not in SHADOW_TICKERS: return data['bars'][ticker]
    rng=random.Random(90100+SHADOW_TICKERS.index(ticker)); prev=80+3*SHADOW_TICKERS.index(ticker); rows=[]
    for r in next(iter(data['bars'].values())):
        op=round(prev*(1+rng.uniform(-.008,.008)),2); cl=round(op*(1+rng.uniform(-.019,.021)),2)
        rows.append(dict(session_date=r['session_date'],open=op,close=cl,high=round(max(op,cl)*1.012,2),low=round(min(op,cl)*.988,2),adjusted_close=cl,volume=rng.randint(200000,9000000))); prev=cl
    return rows


def research(data):
    if os.getenv('MODEL2_PUBLIC_DEMO')=='1' or data['mode']=='demo':
        rows=[]
        for t in EXPANDED_TICKERS:
            b=demo_bars(data,t); cl=b[-1]['adjusted_close']; sma=sum(x['adjusted_close'] for x in b[-50:])/50; mom=cl/b[-21]['adjusted_close']-1
            rows.append(dict(ticker=t,group=EXPANDED_GROUPS[t],universe='shadow' if t in SHADOW_TICKERS else 'core',raw_close=cl,adjusted_sma50=sma,momentum20=mom,entry_filter_pass=cl>sma and mom>0))
        return dict(session=b[-1]['session_date'],rows=rows,complete=True,evaluated=100,failed=0),[]
    reports=private_reports(); return (reports[-1] if reports else None),reports


def rankings(report):
    if not report or not report['complete']: return [],[]
    eligible=sorted((r for r in report['rows'] if r['entry_filter_pass'] is True),key=lambda r:(-r['momentum20'],r['ticker']))
    return [r for r in eligible if r['universe']=='core'][:5],eligible[:5]


def render(data):
    import streamlit as st
    import pandas as pd
    st.subheader('100-stock shadow research')
    st.caption('50 order-enabled core stocks + 50 research-only stocks. Flat-account filters only; no sizing, portfolio caps or order approval.')
    r,history=research(data)
    if r is None: st.info('No saved research report. Run the shadow scanner locally.'); return
    st.caption(('Fictional research illustration' if data['mode']=='demo' else 'Saved research report')+' · Session '+r['session'])
    a,b,c=st.columns(3); a.metric('Evaluated',r['evaluated']); b.metric('Failed',r['failed']); c.metric('Complete sessions after Nov 27',sum(x['complete'] and x['session']>'2026-11-27' for x in history) if data['mode']=='local' else 'Demo')
    if not r['complete']: st.warning('Incomplete scan; comparative rankings suppressed.'); return
    core,expanded=rankings(r)
    for label,items in [('Core top five',core),('Expanded top five',expanded)]:
        st.markdown('**'+label+'**'); st.dataframe(pd.DataFrame([{'Ticker':x['ticker'],'Universe':x['universe'],'Momentum %':round(100*x['momentum20'],2)} for x in items]),hide_index=True)
    if history:
        st.caption('Five distinct complete sessions after Nov 27 are an operational review target, not evidence of superior returns or automatic activation.')
        st.dataframe(pd.DataFrame([{'Session':x['session'],'Evaluated':x['evaluated'],'Failed':x['failed'],'Complete':x['complete']} for x in history[-20:]]),hide_index=True)
