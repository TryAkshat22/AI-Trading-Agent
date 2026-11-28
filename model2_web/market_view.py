"""Read-only visualization data. No network, arbitrary query input or writes."""
from contextlib import closing
from datetime import datetime, timezone
import math, os
import pandas as pd
from model2_universe import MODEL2_TICKERS, MODEL2_GROUPS
from model2_web.analytics import CAL, ro, transactions, positions


def private_only():
    if os.getenv('MODEL2_PUBLIC_DEMO') == '1' or os.getenv('MODEL2_WEB_MODE','demo') != 'local':
        raise PermissionError('Private analytics disabled')


def bars_for(data, ticker, path=None, now=None, sessions=None):
    if ticker not in MODEL2_TICKERS: raise ValueError('Unknown ticker')
    if sessions is not None:
        if len(sessions)!=2 or any(str(pd.Timestamp(x).date())!=x for x in sessions): raise ValueError('Invalid endpoint sessions')
    if data['mode']=='demo':
        f=pd.DataFrame(data['bars'][ticker]).set_index('session_date').sort_index()
        return f.loc[f.index.isin(sessions)] if sessions is not None else f
    private_only()
    now=now or datetime.now(timezone.utc)
    with closing(ro(path)) as c:
        if [r[0] for r in c.execute('SELECT account_id FROM paper_accounts')]!=['model2-paper']:
            raise ValueError('Wrong account')
        query='''SELECT m.session_date,m.open,m.high,m.low,m.close,m.adjusted_close,m.volume,i.retrieved_at_utc
            FROM market_bars m JOIN ingestion_runs i ON m.run_id=i.run_id
            WHERE m.ticker=? AND i.safe_to_use=1 AND i.ticker=m.ticker
            AND julianday(i.retrieved_at_utc)<=julianday(?)
            '''
        args=[ticker,now.isoformat()]
        if sessions is not None: query+=' AND m.session_date IN (?,?)'; args.extend(sessions)
        query+=' ORDER BY m.session_date,julianday(i.retrieved_at_utc) DESC,m.id DESC'
        rows=c.execute(query,args).fetchall()
    result={}
    for r in rows:
        day=r['session_date']
        if day in result: continue
        try:
            cutoff=CAL.session_close(pd.Timestamp(day)); retrieved=pd.Timestamp(r['retrieved_at_utc'])
            if not cutoff<=retrieved<=now: continue
            o,h,l,cl=[float(r[k]) for k in ('open','high','low','close')]
            if not all(math.isfinite(v) and v>0 for v in (o,h,l,cl)) or not l<=min(o,cl)<=max(o,cl)<=h: continue
            item={k:r[k] for k in ('open','high','low','close','adjusted_close','volume')}
            for k in ('adjusted_close','volume'):
                if item[k] is not None:
                    v=float(item[k]); item[k]=v if math.isfinite(v) and (v>0 if k=='adjusted_close' else v>=0) else None
            result[day]=item
        except (ValueError,TypeError,KeyError): continue
    return pd.DataFrame.from_dict(result,orient='index').sort_index()


def aligned_chart(s,b):
    """Shared dates only; retain gaps rather than bridging missing values."""
    both=pd.concat([s.rename('Portfolio'),b.reindex(s.index).rename('SPY proxy')],axis=1)
    both=both.where(both.apply(lambda col: col.map(lambda v: pd.notna(v) and math.isfinite(v) and v>0)))
    both=both.where(both.notna().all(axis=1))
    common=both.dropna()
    if len(common)<2: return pd.DataFrame()
    both=both.loc[common.index[0]:common.index[-1]]
    return (both/common.iloc[0]-1)*100


def period_bounds(end,period='1D'):
    end=pd.Timestamp(end); offsets={'1W':pd.DateOffset(weeks=1),'1M':pd.DateOffset(months=1),'YTD':pd.DateOffset(years=0)}
    base=CAL.previous_session(end) if period=='1D' else CAL.date_to_session(pd.Timestamp(year=end.year,month=1,day=1)-pd.Timedelta(days=1) if period=='YTD' else end-offsets[period],direction='previous')
    return str(base.date()),str(end.date())

def movers(frames, end, period='1D'):
    a,b=period_bounds(end,period); out=[]
    for ticker,frame in frames.items():
        if a not in frame.index or b not in frame.index: continue
        x,y=frame.loc[a,'adjusted_close'],frame.loc[b,'adjusted_close']
        if pd.isna(x) or pd.isna(y) or min(x,y)<=0: continue
        out.append({'Ticker':ticker,'Close':float(frame.loc[b,'close']),'Change %':float((y/x-1)*100)})
    return sorted(out,key=lambda x:(-x['Change %'],x['Ticker'])),a,b


def fill_rows(data, path=None):
    if data['mode']=='demo': return data['fills']
    private_only(); return transactions(path)


def holdings_for(data,row,path=None,trade_path=None):
    if data['mode']=='demo': return sorted(data['holdings'],key=lambda x:-x['Value'])
    private_only()
    # Rebuild with the existing portfolio accounting rules, never write to storage.
    from trading.portfolio import Portfolio
    from decimal import Decimal
    if row['source']=='intraday':
        # Use only fills that existed when this saved snapshot was recorded.
        with closing(ro(trade_path)) as c:
            if [r[0] for r in c.execute('SELECT account_id FROM paper_accounts')]!=['model2-paper']: raise ValueError('Wrong account')
            fills=[dict(r) for r in c.execute("""SELECT execution_session,ticker,side,quantity,fill_price,fees FROM paper_fills
                WHERE execution_session<=? AND julianday(created_at_utc)<=julianday(?)
                ORDER BY execution_session,created_at_utc,fill_id""",(row['session_date'],row['recorded_at_utc']))]
        marks={r['Ticker']:r['Price'] for r in positions(path,row)}
    else:
        fills=[f for f in reversed(transactions(trade_path)) if f['execution_session']<=row['session_date']]
        marks={}
    p=Portfolio(Decimal(str(row['starting_cash'])))
    for f in fills:
        action=p.buy if f['side']=='BUY' else p.sell if f['side']=='SELL' else None
        if action is None: raise ValueError('Unknown fill side')
        action(f['ticker'],int(f['quantity']),f['fill_price'],f['fees'])
    if abs(float(p.cash)-float(row['cash']))>.02 or abs(float(p.realized_pnl)-float(row['realized_pnl']))>.02 or len(p.positions)!=int(row['open_positions']): return []
    out=[]
    for t,pos in p.positions.items():
        if row['source']!='intraday':
            frame=bars_for(data,t,trade_path,sessions=(row['session_date'],row['session_date']))
            if row['session_date'] not in frame.index: return []
            marks[t]=float(frame.loc[row['session_date'],'close'])
        if t not in marks: return []
        price=marks[t]; basis=float(pos.average_cost)*pos.quantity; value=price*pos.quantity
        out.append(dict(Ticker=t,Group=MODEL2_GROUPS.get(t,'Other'),Shares=pos.quantity,Price=price,Value=value,Weight=value/float(row['total_equity'])*100,**{'Cost basis':basis,'P/L':value-basis,'P/L %':(value/basis-1)*100}))
    if abs(sum(x['Value'] for x in out)-float(row['market_value']))>.02: return []
    return sorted(out,key=lambda x:-x['Value'])


def activity(fills):
    rows={}
    for f in fills:
        t=f['ticker']; r=rows.setdefault(t,{'Ticker':t,'Buy capital':0.,'Sell proceeds':0.,'Realized P/L':0.})
        gross=float(f['quantity'])*float(f['fill_price']); fee=float(f['fees'])
        if f['side']=='BUY': r['Buy capital']+=gross+fee
        elif f['side']=='SELL': r['Sell proceeds']+=gross-fee; r['Realized P/L']+=float(f['realized_pnl'])
    return sorted(rows.values(),key=lambda r:-r['Buy capital'])
