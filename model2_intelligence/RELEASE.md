# Production-readiness and public release

## Private workspace (Windows)

Run `powershell -NoProfile -ExecutionPolicy Bypass -File .\run_model2_web_private.ps1` from the repository. On first run, copy a complete newly created restricted Responses API secret from the creation dialog after the launcher prompts; return and press Enter without pasting. The launcher stores a Windows DPAPI encrypted credential under LocalAppData, outside the repository, scoped to your Windows user and machine. Rotate using the same command with `-RotateKey`; revoke the previous key after verifying the replacement. A key previously typed directly into a terminal may remain in history: revocation is essential. Do not share the encrypted file either. DPAPI is not protection from malware running as your user. The private dashboard listens only on loopback. Stop it before launching a public demo locally.

Optional risk-free assumption: obtain a dated 3-month US Treasury yield from https://fred.stlouisfed.org/series/DGS3MO, convert percent to decimal, and set `MODEL2_ANNUAL_RF` and `MODEL2_RF_SOURCE` in the launching terminal. For example, a hypothetical 4% is `0.04`, not `4`. Label with series, observation date and source. Do not describe a constant assumption as a historical daily risk-free series. Without a rate, Sharpe, Sortino and Jensen alpha remain unavailable by design.

## API limits

Only gpt-5.4-nano is enabled for hosted routing. 30 attempted requests per UTC day, 250 attempts per UTC month ($0.004 reserved each). Every attempt reserves budget before network access, including errors and interruptions; no refunds. The application disables hosted routing when the budget is exhausted or the usage ledger is unavailable. Estimates use $0.20/M input and $1.25/M output tokens, no cached discount; missing usage is labeled. The $1 reservation cap is an application control, not a guarantee of provider billing; it cannot cover other clients or prior requests, price changes, or provider billing discrepancies. Keep provider billing protections enabled. No user questions, credentials or portfolio records are written to the usage ledger. Hosted mode sends question text and previous topic/period only, not financial records; avoid personal details in questions.

## Public demonstration

Run `python -m streamlit run model2_web/public_app.py --server.address 127.0.0.1` to preview. Deploy `model2_web/public_app.py` on Streamlit Community Cloud, branch master, Python 3.11 or 3.12. The adjacent `model2_web/requirements.txt` contains public dependencies. Do not configure any secrets or private data paths. This entrypoint forces synthetic mode and disables hosted routing. Do not deploy the root app.py or the private entrypoint. Public demo includes a separately generated fictional scenario: synthetic OHLC, signals, simulated fills, holdings and benchmark. It is not a replay of the trading engine, actual price history, or evidence of strategy returns. Full order and scheduler records are not simulated. The public repository must be audited for private records and secrets before deployment, including prior history. Actual trading data stays outside Git. No remote private MCP deployment is included.

## Verification

Run the full pytest suite, preview both entrypoints separately, verify public synthetic label and disabled hosted routing, verify private hosted routing and usage counters, inspect staged contents, then publish. Verify scheduled execution on a subsequent trading session. No trading strategies or scheduler settings changed in this release.
