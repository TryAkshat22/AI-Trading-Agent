# Stage 3.2: Conversational web analyst

Base archive commit: `fbd1785d2f06d3d7432d34687d6602943f557ada`.

Extract the patch into the repository root; only the listed files change. No trading modules, task schedules, database schemas or recorded trades change. No actual portfolio exports or secrets are included.

## Verify locally

```powershell
.\.venv\Scripts\python.exe -m pytest .\tests\test_model2_analyst.py .\tests\test_model2_intelligence.py .\tests\test_model2_web_data.py .\tests\test_model2_reliability.py -q
$env:MODEL2_WEB_MODE = 'local'
$env:MODEL2_PERFORMANCE_DB = "$env:LOCALAPPDATA\PaperTradingAgent\model2_performance.db"
.\.venv\Scripts\python.exe -m streamlit run .\model2_web\app.py --server.address 127.0.0.1
```

Use AI Analyst; start with `Give me a full report`, `Compare my portfolio with SPY`, then `What about active trading?`. Local keyword routing is free and requires no credentials. Every answer has inspectable tool evidence. The conversation is held in Streamlit session state, capped at 12 exchanges, separated by local/demo mode. The initial chart in Analytics is always all-time; the second period selector governs the additional metrics.

## Optional hosted intent routing

Install separately: ` .\.venv\Scripts\python.exe -m pip install -r .\model2_web\requirements-llm.txt ` (without backticks). Configure `OPENAI_API_KEY` in your local process environment using your own API key, not in code, chat, Git or a public configuration file. Set `MODEL2_LLM_MODEL` to a Structured Outputs-capable model available to your API account. Restart the dashboard from that same terminal. Open AI Analyst and opt in to hosted routing. API billing is separate from ChatGPT/Copilot subscriptions. If the model refuses, returns invalid output or fails, the UI explicitly falls back to local routing. `store=False` is passed, but it is not a promise of zero provider retention.

The hosted model receives the typed question and prior validated topic/period selection only. It selects topics and time periods from a fixed schema; all numbers, factual statements and narrative templates are rendered from locally retrieved data. It never sees raw tool results automatically and cannot generate arbitrary SQL, execute commands, or select filesystem paths. This is deliberately narrower than unrestricted LLM analysis. A valid but wrong topic selection remains possible; inspect the selected period and evidence. Do not type private data into a hosted question. Keep the actual-data UI bound to localhost. No authentication for a public web server is included.

## Metrics and ledger coverage

ACTIVE uses the NYSE close immediately preceding the first persisted Model 2 fill as its baseline, so the first trade day's return is captured. If the baseline is missing, ACTIVE returns unavailable. ALL includes the account's idle cash period. Neither period is a counterfactual strategy backtest.

Risk-free rate remains optional. For a methodology test only, set `MODEL2_ANNUAL_RF='0.04'` and `MODEL2_RF_SOURCE='Illustrative 4% annual effective rate; not a market quote'` in PowerShell (using `$env:` prefixes). For actual reporting, select a documented rate and label the instrument, date and conversion method. This is a constant effective annual assumption, not a historical daily Treasury series. No rate is automatically downloaded. To remove the assumption, remove both environment variables. The MCP launcher inherits environment configuration from its parent; restart VS Code with the intended variables or configure them in its local launcher. Do not commit private configuration.

The health service includes all-time distinct Model 2 order counts (resolved denominator = filled + expired + other rejected, pending excluded); inconsistent records suppress rates. The past-window list remains capped at 100 and is not the rate denominator. Decision-run records are exposed in the existing get_signals tool, but individual ticker rankings are not available. No missed-order P/L is estimated. Existing seven MCP tool names are preserved; restart the local MCP server after installation to refresh descriptions and code. The updated GitHub agent profile adds financial reasoning instructions, but cannot guarantee that an independent LLM follows them. No remote MCP endpoint is provided.

## Validation

39 targeted tests passed in the packaging environment (9 new + 30 existing). Provider call is mocked; live API, Streamlit UI, Windows full regression suite and MCP transport after update still require local verification. The expected full count is 623 if the baseline contained 614 tests. Do not commit until tests and local interface checks pass.
