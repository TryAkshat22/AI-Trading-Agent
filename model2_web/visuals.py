"""Presentation helpers; all displayed data come from validated read-only readers."""
import pandas as pd
import streamlit as st
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from model2_web.market_view import bars_for, movers, period_bounds, fill_rows, activity
from model2_universe import MODEL2_TICKERS


def plot(fig,height=360):
    fig.update_layout(height=height,template='plotly_dark',paper_bgcolor='#101827',plot_bgcolor='#101827',font=dict(color='#c4d0df',size=12),margin=dict(l=12,r=12,t=24,b=18),legend=dict(orientation='h',y=1.08),hovermode='x unified')
    fig.update_xaxes(gridcolor='#26364c'); fig.update_yaxes(gridcolor='#26364c')
    st.plotly_chart(fig,use_container_width=True,config={'displaylogo':False,'scrollZoom':False})


def table(rows):
    if not rows: st.info('No eligible records.'); return
    df=pd.DataFrame(rows)
    formats={k:st.column_config.NumberColumn(format='%.2f%%' if k.endswith('%') or k=='Weight' else '$%.2f') for k in df.columns if k in ('Price','Value','Weight','Cost basis','P/L','P/L %','Buy capital','Sell proceeds','Realized P/L','Close','Change %','Momentum %','SMA50','fill_price','fees','realized_pnl')}
    st.dataframe(df,hide_index=True,use_container_width=True,column_config=formats)


def portfolio_detail(holdings,fills):
    st.subheader('Individual holdings')
    if holdings:
        table(holdings)
        eligible=[r for r in holdings if r.get('P/L %') is not None]
        if eligible:
            best=max(eligible,key=lambda r:r['P/L %']); worst=min(eligible,key=lambda r:r['P/L %'])
            a,b=st.columns(2); a.metric('Best open position',best['Ticker'],f"{best['P/L %']:+.2f}%"); b.metric('Worst open position',worst['Ticker'],f"{worst['P/L %']:+.2f}%")
            st.caption('Unrealized return relative to recorded cost basis; excludes closed positions.')
        groups=pd.DataFrame(holdings).groupby('Group')['Value'].sum() if 'Group' in holdings[0] else None
        if groups is not None: plot(go.Figure(go.Bar(x=groups.values,y=groups.index,orientation='h',marker_color='#60a5fa')),280)
    else: st.info('Position marks or cost basis unavailable or do not reconcile with saved valuation.')
    st.subheader('Capital deployed and recovered'); st.caption('Lifetime completed fills only; buy cost includes fees, sale proceeds net of fees. Turnover is not current allocation.')
    capital=activity(fills)
    if capital:
        df=pd.DataFrame(capital); fig=go.Figure()
        fig.add_trace(go.Bar(x=df['Ticker'],y=df['Buy capital'],name='Buy capital',marker_color='#60a5fa'))
        fig.add_trace(go.Bar(x=df['Ticker'],y=df['Sell proceeds'],name='Sell proceeds',marker_color='#34d399'))
        fig.update_layout(barmode='group'); fig.update_yaxes(tickprefix='$'); plot(fig,310)
    table(capital)


def markets(data,path,end):
    st.caption('Fictional market history; no live quotes.' if data['mode']=='demo' else 'Stored, quality-checked completed daily bars. Missing or stale sessions are excluded.')
    period=st.radio('Market mover window',['1D','1W','1M','YTD'],horizontal=True)
    # Use latest completed exchange session, not an arbitrary stale saved day.
    if data['mode']=='local':
        from datetime import datetime, timezone
        from model2_web.analytics import CAL
        now=datetime.now(timezone.utc); day=pd.Timestamp(now.astimezone(__import__('zoneinfo').ZoneInfo('America/New_York')).date())
        day=CAL.date_to_session(day,direction='previous')
        if now<CAL.session_close(day): day=CAL.previous_session(day)
        end=str(day.date())
    from model2_shadow_universe import EXPANDED_TICKERS, SHADOW_TICKERS
    from model2_web.shadow_view import demo_bars, research
    universe=st.radio('Research universe',['Core 50','Expanded 100'],horizontal=True)
    tickers=EXPANDED_TICKERS if universe=='Expanded 100' else MODEL2_TICKERS
    report=None
    if universe=='Expanded 100' and data['mode']=='local': report,_=research(data)
    def get_bars(t, sessions=None):
        if t not in SHADOW_TICKERS: return bars_for(data,t,path,sessions=sessions)
        raw=demo_bars(data,t) if data['mode']=='demo' else (report or {}).get('bars',{}).get(t,[])
        if not raw: return pd.DataFrame()
        f=pd.DataFrame(raw).set_index('session_date').sort_index()
        return f.loc[f.index.isin(sessions)] if sessions is not None else f
    frames={}; bounds=period_bounds(end,period)
    for t in tickers:
        try: frames[t]=get_bars(t,sessions=bounds)
        except Exception: continue
    rows,a,b=movers(frames,end,period); st.caption(f'Adjusted-close change · {a} to {b} · Coverage {len(rows)}/{len(tickers)}')
    x,y=st.columns(2)
    with x: st.subheader('Top gainers'); table([r for r in rows if r['Change %']>0][:5])
    with y: st.subheader('Top losers'); table([r for r in reversed(rows) if r['Change %']<0][:5])
    if data['mode']=='local':
        with st.expander('Latest session observations (intraday when available)'):
            if st.button('Read latest session movers'):
                try:
                    from model2_agent_data import market_movers
                    m=market_movers(); st.caption(m['message']); table(m['gainers']); table(m['losers'])
                except Exception: st.info('Latest-session observations unavailable.')
    st.divider(); st.subheader('Stock Explorer')
    t=st.selectbox('Ticker',tickers); window=st.radio('History',['1M','3M','ALL'],index=1,horizontal=True); show_sma=st.checkbox('Show adjusted SMA50',True); show_vol=st.checkbox('Show volume',True)
    try: f=get_bars(t)
    except Exception: f=pd.DataFrame()
    if t in SHADOW_TICKERS: st.caption('Research only · No production orders or fills for this ticker.')
    if f.empty: st.info('No validated daily bars. Run a new local shadow scan to collect research history.'); return
    from model2_web.analytics import CAL
    # Preserve gaps and avoid calculating indicators across missing sessions.
    idx=[str(x.date()) for x in CAL.sessions_in_range(f.index[0],f.index[-1])]; f=f.reindex(idx)
    f['sma']=f.adjusted_close.rolling(50,min_periods=50).mean(); f['mom']=(f.adjusted_close/f.adjusted_close.shift(20)-1).where(f.adjusted_close.rolling(21,min_periods=21).count()==21)
    # SMA is adjusted; convert to raw-price scale only using that day's ratio.
    f['sma_raw']=f.sma*f.close/f.adjusted_close
    if window!='ALL': f=f.loc[str((pd.Timestamp(f.index[-1])-pd.DateOffset(months=1 if window=='1M' else 3)).date()):]
    fig=make_subplots(rows=2 if show_vol else 1,cols=1,shared_xaxes=True,row_heights=[.78,.22] if show_vol else [1],vertical_spacing=.05)
    fig.add_trace(go.Candlestick(x=f.index,open=f.open,high=f.high,low=f.low,close=f.close,name=t,increasing_line_color='#34d399',decreasing_line_color='#fb7185'),row=1,col=1)
    if show_sma: fig.add_trace(go.Scatter(x=f.index,y=f.sma_raw,name='Adjusted SMA50 (raw scale)',connectgaps=False,line=dict(color='#fbbf24',width=1.5)),row=1,col=1)
    if show_vol: fig.add_trace(go.Bar(x=f.index,y=f.volume,name='Volume',marker_color='#526b8a'),row=2,col=1)
    try: fills=fill_rows(data,path)
    except Exception: fills=[]
    for side,symbol,color in [('BUY','triangle-up','#34d399'),('SELL','triangle-down','#fb7185')]:
        matched=[r for r in fills if r['ticker']==t and r['side']==side and r['execution_session'] in f.index]
        if matched: fig.add_trace(go.Scatter(x=[r['execution_session'] for r in matched],y=[float(r['fill_price']) for r in matched],mode='markers',marker=dict(symbol=symbol,size=11,color=color,line=dict(color='white',width=1)),name=side+' fills'),row=1,col=1)
    fig.update_xaxes(type='category',rangeslider_visible=False,nticks=8); plot(fig,470)
    v=f['mom'].iloc[-1]; st.caption(f'Last stored session {f.index[-1]} · 20-session adjusted momentum: '+(f'{v:+.2%}' if pd.notna(v) else 'unavailable')+' · Markers are recorded fills, not pending orders.')
