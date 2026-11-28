import json, random, math
from datetime import timedelta
import pandas as pd
from model2_web.analytics import CAL
from model2_universe import MODEL2_TICKERS, MODEL2_GROUPS
from pathlib import Path

def generate():
    rng=random.Random(1729)
    days=CAL.sessions_in_range('2025-08-01','2026-01-15'); dates=[str(d.date()) for d in days]
    bars={}
    for j,t in enumerate(MODEL2_TICKERS):
        prev=70+j*4; rows=[]
        for i,d in enumerate(dates):
            op=round(prev*(1+rng.uniform(-.008,.008)),2); cl=round(op*(1+.001+ .005*math.sin(i/12+j)+rng.uniform(-.016,.016)),2)
            hi=round(max(op,cl)*(1+rng.uniform(.002,.018)),2); lo=round(min(op,cl)*(1-rng.uniform(.002,.018)),2)
            rows.append(dict(session_date=d,open=op,high=hi,low=lo,close=cl,adjusted_close=cl,volume=rng.randint(200000,9000000))); prev=cl
        bars[t]=rows
    cash=10000.; held={}; fills=[]; daily=[]; realized=0.; signals=[]; queue=[]; bench=[]; level=500.
    for i,d in enumerate(dates):
        if i<55: continue
        # Simplified demonstration, prior-close decisions filled at next open, not engine replay.
        for t,side in queue:
            p=bars[t][i]['open']; eq=cash+sum(q*bars[k][i]['open'] for k,(q,c) in held.items()); invested=eq-cash
            if side=='SELL':
                if t not in held: continue
                q,c=held.pop(t); pnl=round(q*(p-c),2); cash=round(cash+q*p,2); realized=round(realized+pnl,2)
            else:
                if t in held or len(held)>=10: continue
                q=max(0,int(min(eq*.10,eq*.70-invested,cash-eq*.30)/p)); pnl=0
                if not q: continue
                cash=round(cash-q*p,2); held[t]=(q,p)
            fills.append(dict(execution_session=d,ticker=t,side=side,quantity=q,fill_price=p,fees=0,realized_pnl=pnl))
        mv=round(sum(q*bars[t][i]['close'] for t,(q,c) in held.items()),2); eq=round(cash+mv,2)
        daily.append(dict(session_date=d,starting_cash=10000,cash=cash,market_value=mv,total_equity=eq,realized_pnl=realized,total_return_pct=(eq/10000-1)*100,open_positions=len(held),recorded_at_utc=CAL.session_close(days[i]).isoformat(),source='synthetic close'))
        level=round(level*(1+rng.uniform(-.012,.014)),2); bench.append(dict(session_date=d,adjusted_close=level))
        signals=[]; candidates=[]; queue=[]
        for t in MODEL2_TICKERS:
            cl=bars[t][i]['close']; sma=sum(x['close'] for x in bars[t][i-49:i+1])/50; mom=cl/bars[t][i-20]['close']-1; ok=cl>sma and mom>0
            signal=('HOLD' if ok else 'EXIT') if t in held else ('BUY' if ok else 'NO_TRADE')
            s=dict(Ticker=t,Signal=signal,Close=cl,SMA50=round(sma,4),**{'Momentum %':mom*100,'Selected':False}); signals.append(s)
            if signal=='EXIT': queue.append((t,'SELL')); s['Selected']=True
            elif signal=='BUY': candidates.append(s)
        counts={}; n=0
        for s in sorted(candidates,key=lambda x:(-x['Momentum %'],x['Ticker'])):
            t=s['Ticker']; g=MODEL2_GROUPS[t]
            if n>=5 or counts.get(g,0)>=2: continue
            counts[g]=counts.get(g,0)+1; n+=1; queue.append((t,'BUY')); s['Selected']=True
    holdings=[]
    for t,(q,c) in held.items():
        p=bars[t][-1]['close']; v=q*p; basis=q*c
        holdings.append(dict(Ticker=t,Group=MODEL2_GROUPS[t],Shares=q,Price=p,Value=v,Weight=v/daily[-1]['total_equity']*100,**{'Cost basis':basis,'P/L':v-basis,'P/L %':(v/basis-1)*100}))
    assert fills and any(x['side']=='SELL' for x in fills) and holdings
    with Path(__file__).with_name('demo.json').open('w',encoding='utf-8') as f: json.dump(dict(mode='demo',notice='Entirely synthetic; simplified illustrative next-open fills, not a backtest or actual results.',daily=daily,intraday=[],bars=bars,benchmark=bench,fills=list(reversed(fills)),holdings=holdings,signals=signals),f,separators=(',',':'),allow_nan=False)
    print(len(daily),len(fills),len(holdings),daily[-1])

if __name__=="__main__":
    generate()
