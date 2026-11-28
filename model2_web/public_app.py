"""Public entrypoint: fixed demo mode; never uses private records or hosted API."""
import os,runpy
from pathlib import Path
os.environ['MODEL2_PUBLIC_DEMO']='1'
os.environ['MODEL2_WEB_MODE']='demo'
for name in ('OPENAI_API_KEY','MODEL2_LLM_MODEL','MODEL2_PERFORMANCE_DB','PAPER_TRADING_MODEL2_DB_PATH','MODEL2_BENCHMARK_CSV','MODEL2_BENCHMARK_LABEL','MODEL2_ANNUAL_RF','MODEL2_RF_SOURCE','TRADING_AGENT_DB_PATH','OPENAI_ORG_ID','OPENAI_PROJECT_ID','OPENAI_BASE_URL','OPENAI_ADMIN_KEY','AZURE_OPENAI_API_KEY'):
    os.environ.pop(name,None)
runpy.run_path(str(Path(__file__).with_name('app.py')),run_name='__main__')
