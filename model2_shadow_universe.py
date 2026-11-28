"""Research universe only. Never imported by the production decision engine."""
from model2_universe import MODEL2_TICKERS, MODEL2_GROUPS

ADDITIONS = {
    'Financials': ('V','MA','BRK-B','AXP','BLK','SCHW','SPGI','ICE'),
    'Health Care': ('MRK','PFE','ABT','TMO','DHR','ISRG','AMGN','GILD'),
    'Industrials': ('UNP','UPS','RTX','LMT','DE','PH','WM','GD'),
    'Consumer Discretionary': ('MCD','LOW','BKNG','SBUX','TJX','NKE'),
    'Consumer Staples': ('KO','PEP','CL','MDLZ','KMB','PM'),
    'Energy': ('EOG','SLB','MPC','PSX'),
    'Utilities': ('DUK','SO','AEP','EXC'),
    'Real Estate': ('PLD','AMT','O'),
    'Materials': ('SHW','FCX'),
    'Communication Services': ('TMUS',),
}
SHADOW_TICKERS = tuple(t for group in ADDITIONS.values() for t in group)
EXPANDED_TICKERS = MODEL2_TICKERS + SHADOW_TICKERS
EXPANDED_GROUPS = {**MODEL2_GROUPS, **{t:g for g, ts in ADDITIONS.items() for t in ts}}
if len(SHADOW_TICKERS) != 50 or len(set(EXPANDED_TICKERS)) != 100:
    raise RuntimeError('Invalid shadow universe')
