import os,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from model2_web.data import load_local,load_demo,latest
from model2_web.analytics import PERIODS,series,risk,positions,transactions
from model2_intelligence.service import Intelligence
from model2_web.market_view import aligned_chart, fill_rows
from model2_web.visuals import plot, table, portfolio_detail, markets

st.set_page_config(page_title='Model 2 | Portfolio Intelligence',page_icon='📈',layout='wide')
st.markdown('''<style>
.stApp {background:#0b1220;color:#e5edf8} [data-testid="stSidebar"] {background:#101a2b} .block-container {padding-top:2.5rem;max-width:1500px} [data-testid="stMetric"] {background:#121e30;border:1px solid #26364c;border-radius:10px;padding:16px} [data-testid="stMetricLabel"] {color:#a4b4ca} h1,h2,h3 {letter-spacing:-.035em} [data-testid="stSidebar"] h1 {font-size:1.45rem} </style>''',unsafe_allow_html=True)
mode='demo' if os.getenv('MODEL2_PUBLIC_DEMO')=='1' else os.environ.get('MODEL2_WEB_MODE','demo'); path=os.environ.get('MODEL2_PERFORMANCE_DB')
try:
    if mode=='local':
        if not path: raise ValueError('Set MODEL2_PERFORMANCE_DB')
        data=load_local(path)
    elif mode=='demo': data=load_demo()
    else: raise ValueError('Unknown mode')
except Exception: st.error('Configured data unavailable. No demo fallback.'); st.stop()
row=latest(data)
if not row: st.warning('No saved valuations'); st.stop()
trade_path=Path(os.environ.get('PAPER_TRADING_MODEL2_DB_PATH') or Path(path).with_name('trading_agent_model2.db')) if mode=='local' else None
st.sidebar.title('MODEL 2')
st.sidebar.caption('PORTFOLIO INTELLIGENCE · v1.1')
page=st.sidebar.radio('Workspace',['Overview','Portfolio','Markets','Signals','Analytics','Transactions','AI Analyst','System Health'],label_visibility='collapsed')
st.sidebar.divider(); st.sidebar.caption('PAPER TRADING / READ ONLY'); st.sidebar.button('Refresh data')
st.title(page)
if mode=='demo': st.info('DEMONSTRATION · Fictional prices and simulated fills. Not actual market data, backtest results or investment performance.')
else: st.caption('LOCAL WORKSPACE · Saved paper-trading valuations · Read only')
def money(x): return f'${float(x):,.2f}'
def stamp(x): return pd.Timestamp(x).tz_convert('America/New_York').strftime('%b %d, %Y · %I:%M %p ET')
def metrics():
    a,b,c,d=st.columns(4); a.metric('Portfolio equity',money(row['total_equity']),f"{float(row['total_return_pct']):+.2f}% all time"); b.metric('Cash',money(row['cash'])); c.metric('Invested',money(row['market_value'])); d.metric('Open positions',row['open_positions']); st.caption(f"Saved {row['source']} | Session {row['session_date']} | Recorded {stamp(row['recorded_at_utc'])}")
def chart(period):
    s=series(data,period,row['session_date']); obs=s.dropna()
    overlay=st.checkbox('Compare with SPY (S&P 500 proxy)',value=period!='1D',disabled=period=='1D',key='overlay_'+page)
    if overlay and period!='1D':
        try:
            b,label=Intelligence.from_env().benchmark_levels(); matched=aligned_chart(s,b)
            if not matched.empty:
                display=st.radio('Comparison scale',['Return %','Growth of $10,000'],horizontal=True,key='scale_'+page)
                values=matched if display=='Return %' else 10000*(1+matched/100)
                fig=go.Figure()
                for col,color in [('Portfolio','#60a5fa'),('SPY proxy','#94a3b8')]:
                    fig.add_trace(go.Scatter(x=values.index,y=values[col],name=col,connectgaps=False,line=dict(color=color,width=2.5 if col=='Portfolio' else 1.8,dash='solid' if col=='Portfolio' else 'dash')))
                fig.update_yaxes(ticksuffix='%' if display=='Return %' else '',tickprefix='$' if display!='Return %' else ''); fig.update_xaxes(rangebreaks=[dict(bounds=['sat','mon'])]); plot(fig)
                end=matched.dropna().iloc[-1]; x,y,z=st.columns(3); x.metric('Portfolio',f"{end.iloc[0]:+.2f}%"); y.metric('Benchmark',f"{end.iloc[1]:+.2f}%"); z.metric('Difference',f"{end.iloc[0]-end.iloc[1]:+.2f} pp")
                st.caption(f'{label} · Matched closes {matched.index[0].date()} to {matched.index[-1].date()} · Common starting return 0%; gaps retained.')
                return
            st.info('Insufficient matching benchmark dates; showing portfolio only.')
        except Exception: st.info('Benchmark unavailable; showing portfolio only.')
    if obs.empty: st.info('No saved valuations in this period.'); return
    change=(obs.iloc[-1]/obs.iloc[0]-1)*100 if len(obs)>1 and obs.iloc[0]>0 else None
    st.metric('Recorded period change',f'{change:+.2f}%' if change is not None else 'N/A')
    color='#35d5a0' if change is None or change>=0 else '#fb7185'
    fig=go.Figure(go.Scatter(x=s.index,y=s,mode='lines+markers',connectgaps=False,line=dict(color=color,width=2.5),marker=dict(size=5),hovertemplate='%{x}<br>$%{y:,.2f}<extra></extra>'))
    fig.update_layout(height=360,paper_bgcolor='#0b1220',plot_bgcolor='#0b1220',font_color='#a4b4ca',margin=dict(l=10,r=15,t=12,b=15),yaxis=dict(tickprefix='$',tickformat=',.0f',gridcolor='#26364c'),xaxis=dict(showgrid=False),showlegend=False)
    if period!='1D': fig.update_xaxes(rangebreaks=[dict(bounds=['sat','mon'])])
    st.plotly_chart(fig,use_container_width=True,config={'displaylogo':False,'displayModeBar':False})
    st.caption(f'{len(obs)} saved points · {int(s.isna().sum())} missing internal intervals · No interpolation. Lines connect adjacent recorded intervals only.')
    if period!='1D' and obs.index[-1].date().isoformat()<row['session_date']: st.warning(f"Closing history ends {obs.index[-1].date()}; latest valuation is {row['session_date']}. Current intraday equity is not a closing value.")
    if period=='1D': st.caption('Intraday chart uses 15-minute bucket times in Eastern Time, not exact recording times.')
def allocation():
    st.subheader('Capital allocation'); labels=['Invested','Cash']; vals=[float(row['market_value']),float(row['cash'])]
    try:
        h=Intelligence.from_env().get_portfolio().get('holdings')
        if h: labels=[r['Ticker'] for r in h]+['Cash']; vals=[r['Value'] for r in h]+[float(row['cash'])]
    except Exception: pass
    fig=go.Figure(go.Pie(labels=labels,values=vals,hole=.72,textinfo='percent')); fig.update_layout(height=330,margin=dict(l=0,r=0,t=10,b=10),paper_bgcolor='#0b1220',font_color='#a4b4ca',legend=dict(orientation='h')); st.plotly_chart(fig,use_container_width=True,config={'displayModeBar':False})
def local_agent_data():
    if mode!='local': st.info('This workspace requires local Model 2 data. Demo mode does not invent market signals.'); return None
    try:
        import model2_agent_data as a
        return a
    except Exception as e: st.warning('Local integration unavailable.'); return None
if page=='Overview':
    metrics(); left,right=st.columns([2.4,1]);
    with left:
        st.subheader('Equity curve'); periods=PERIODS if mode=='local' else PERIODS[1:]; period=st.radio('Period',periods,index=len(periods)-1,horizontal=True); chart(period)
    with right: allocation()
    st.subheader('Latest closing records'); st.dataframe(pd.DataFrame(data['daily'][-5:])[['session_date','total_equity','source']] if data['daily'] else pd.DataFrame(),hide_index=True,use_container_width=True)
elif page=='Portfolio':
    metrics(); allocation()
    try: h=Intelligence.from_env().get_portfolio().get('holdings') or []
    except Exception: h=[]
    try: fills=fill_rows(data,trade_path)
    except Exception: fills=[]
    portfolio_detail(h,fills)
elif page=='Markets':
    try: markets(data,trade_path,row['session_date'])
    except Exception: st.warning('Market analytics unavailable for configured records.')
elif page=='Signals':
    from model2_web.shadow_view import render as render_shadow
    render_shadow(data)
    st.divider()
    st.subheader('Trading decision records')
    try:
        result=Intelligence.from_env().get_signals(); st.caption(result['reason'])
        if result.get('signals'): table(sorted(result['signals'],key=lambda r:-r['Momentum %']))
        if result.get('decision_runs'): st.dataframe(pd.DataFrame(result['decision_runs']),hide_index=True)
        if mode=='local': st.info('Individual persisted ticker signals remain unavailable; no scan or order creation.')
    except Exception: st.warning('Decision records unavailable.')
elif page=='Analytics':
    st.subheader('Historical risk'); s=series(data,'ALL',row['session_date']); r=risk(s); a,b,c=st.columns(3); a.metric('Observed max drawdown',f"{r['drawdown']:.2%}" if r['drawdown'] is not None else 'N/A'); b.metric('Annualized volatility',f"{r['volatility']:.2%}" if r['volatility'] is not None else 'N/A'); c.metric('Adjacent daily returns',r['n_returns']); st.caption('Volatility requires at least 20 adjacent daily returns; drawdown uses observed closes and may understate losses during missing sessions.'); chart('ALL'); 
    try:
        intel=Intelligence.from_env(); selected=st.radio('Risk and benchmark measurement period',['ALL','ACTIVE','1M','3M','YTD','1W'],horizontal=True); advanced=intel.get_risk_metrics(selected)['metrics']; bench=intel.get_benchmark(selected)
        st.caption('The equity chart above shows all-time history. The selected period applies to metrics below; ACTIVE starts at the close before the first fill.')
        x,y,z=st.columns(3); x.metric('Selected-period return',f"{advanced['period_return']:.2%}" if advanced['period_return'] is not None else 'N/A'); y.metric('Selected-period drawdown',f"{advanced['drawdown']:.2%}" if advanced['drawdown'] is not None else 'N/A'); z.metric('Selected-period volatility',f"{advanced['volatility']:.2%}" if advanced['volatility'] is not None else 'N/A')
        st.subheader('Risk-adjusted returns'); a,b=st.columns(2); a.metric('Sharpe',f"{advanced['sharpe']:.3f}" if advanced['sharpe'] is not None else 'N/A'); b.metric('Sortino',f"{advanced['sortino']:.3f}" if advanced['sortino'] is not None else 'N/A'); st.caption(f"Annual risk-free assumption: {advanced['annual_rf']} (decimal rate; None means not configured) · {advanced.get('rf_source') or 'No source'}")
        st.subheader('Benchmark comparison')
        if bench.get('status')=='ok':
            m=bench['metrics']; a,b,c,d=st.columns(4)
            a.metric('Portfolio',f"{m['portfolio_return']:.2%}"); b.metric('Benchmark',f"{m['benchmark_return']:.2%}"); c.metric('Excess return',f"{m['excess_return']*100:+.2f} pp"); d.metric('Beta',f"{m['beta']:.3f}" if m['beta'] is not None else 'N/A')
            st.caption(f"{bench['benchmark']} · {m['first_session']} to {m['last_session']} · {m['paired_daily_returns']} paired daily returns")
            st.metric('Annualized Jensen alpha',f"{m['annualized_alpha']:.2%}" if m['annualized_alpha'] is not None else 'N/A')
            with st.expander('Calculation evidence'): st.json(bench)
        else: st.info('Benchmark unavailable for this period.')
    except Exception as e: st.warning('Advanced analytics unavailable.')
elif page=='Transactions':
    st.caption('Completed simulated fills only. Pending orders are not counted as trades.')
    try:
        fills=fill_rows(data,trade_path); side=st.radio('Side',['ALL','BUY','SELL'],horizontal=True)
        table([r for r in fills if side=='ALL' or r['side']==side])
    except Exception: st.warning('Transactions unavailable.')
elif page=='AI Analyst':
    from model2_web.analyst_ui import render
    render()
else:
    metrics(); st.write(f"Daily records: {len(data['daily'])} | Intraday records: {len(data['intraday'])}")
    st.caption('Saved valuation timestamps are evidence of data collection, not proof of task health.')
    if mode=='demo': st.info('Fixed fictional dataset only. No actual scheduler, pending orders, private database or paid API access in this demonstration.')
    if mode=='local':
        try:
            ops=Intelligence.from_env().get_system_health().get('operations') or {}
            st.subheader('Recorded task outcomes')
            outcomes=ops.get('task_outcomes',{})
            st.dataframe(pd.DataFrame([{'Task':k,'Latest status':v['status'],'Last run':(v.get('last_outcome') or {}).get('finished_at'),'Last non-skip':(v.get('last_non_skip') or {}).get('status')} for k,v in outcomes.items()]),hide_index=True)
            st.subheader('Order statistics'); st.write(ops.get('order_statistics',{'status':'unavailable'}))
            st.subheader('Closing valuation coverage')
            st.write(ops.get('closing_coverage',{'status':'unavailable'}))
            st.subheader('Unfilled orders past execution window')
            if 'unfilled_past_window' not in ops: st.warning('Operational audit unavailable.')
            elif ops['unfilled_past_window']: st.dataframe(pd.DataFrame(ops['unfilled_past_window']),hide_index=True)
            else: st.info('No pending or expired orders found past cutoff.')
            st.caption(ops.get('note',''))
        except Exception as exc: st.warning('Operational audit unavailable.')
    if mode=='local' and st.button('Inspect Windows scheduled tasks'):
        a=local_agent_data()
        if a:
            try: st.dataframe(pd.DataFrame([{'task':k,**(v or {'State':'UNKNOWN'})} for k,v in a.all_task_statuses().items()]),hide_index=True)
            except Exception: st.warning('Task status unavailable.')
    with st.expander('Valuation records'): st.dataframe(pd.DataFrame(data['daily']),hide_index=True); st.dataframe(pd.DataFrame(data['intraday']),hide_index=True)
