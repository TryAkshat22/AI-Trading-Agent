"""Persistent conservative request budget, separate from trading databases."""
import os, sqlite3
from pathlib import Path
from datetime import datetime, timezone
from contextlib import closing

DAILY_LIMIT=30
MONTHLY_MICRODOLLARS=1_000_000
RESERVATION=4_000  # $0.004 conservative estimate per attempt; never refunded
MODEL='gpt-5.4-nano'
class BudgetExceeded(RuntimeError): pass

def path():
    return Path(os.environ.get('LOCALAPPDATA',str(Path.home()/'.local/share')))/'PaperTradingAgent'/'model2_api_usage.sqlite3'

def _connect(p):
    if os.getenv("MODEL2_PUBLIC_DEMO")=="1": raise BudgetExceeded("Usage ledger is private only")
    p=Path(p); p.parent.mkdir(parents=True,exist_ok=True)
    c=sqlite3.connect(p,timeout=10)
    c.execute('CREATE TABLE IF NOT EXISTS attempts(id INTEGER PRIMARY KEY, day TEXT NOT NULL, month TEXT NOT NULL, reserved INTEGER NOT NULL, estimated INTEGER, outcome TEXT NOT NULL)')
    return c

def reserve(p=None, now=None):
    if os.getenv('MODEL2_PUBLIC_DEMO')=='1' or os.getenv('MODEL2_WEB_MODE')!='local': raise BudgetExceeded('Hosted routing is private only')
    now=now or datetime.now(timezone.utc); day=now.strftime('%Y-%m-%d'); month=day[:7]
    with closing(_connect(p or path())) as c, c:
        c.execute('BEGIN IMMEDIATE')
        n=c.execute('SELECT count(*) FROM attempts WHERE day=?',(day,)).fetchone()[0]
        spent=c.execute('SELECT coalesce(sum(reserved),0) FROM attempts WHERE month=?',(month,)).fetchone()[0]
        if n>=DAILY_LIMIT or spent+RESERVATION>MONTHLY_MICRODOLLARS: raise BudgetExceeded('Application request budget reached')
        return c.execute('INSERT INTO attempts(day,month,reserved,outcome) VALUES(?,?,?,?)',(day,month,RESERVATION,'reserved')).lastrowid

def finish(identifier, usage=None, p=None):
    estimated=None
    if usage is not None:
        i=getattr(usage,'input_tokens',None); o=getattr(usage,'output_tokens',None)
        if isinstance(i,int) and isinstance(o,int) and min(i,o)>=0:
            estimated=(i*20+o*125+99)//100  # microdollars; standard uncached rates
    with closing(_connect(p or path())) as c, c:
        c.execute('UPDATE attempts SET estimated=?,outcome=? WHERE id=?',(estimated,'completed' if estimated is not None else 'unknown',identifier))

def summary(p=None,now=None):
    now=now or datetime.now(timezone.utc); day=now.strftime('%Y-%m-%d'); month=day[:7]
    with closing(_connect(p or path())) as c:
        n=c.execute('SELECT count(*) FROM attempts WHERE day=?',(day,)).fetchone()[0]
        total,res,est,unknown=c.execute('SELECT count(*),coalesce(sum(reserved),0),coalesce(sum(estimated),0),count(*)-count(estimated) FROM attempts WHERE month=?',(month,)).fetchone()
    return dict(today=n,month_attempts=total,reserved_usd=res/1e6,estimated_usd=est/1e6,unknown_attempts=unknown)
