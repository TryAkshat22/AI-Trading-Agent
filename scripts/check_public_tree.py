"""Pre-publication checks of TRACKED or staged Git blobs, not a history audit.
Never prints matched credentials. A heuristic check, not a full secret scanner.
"""
import argparse
from pathlib import PurePosixPath
import re
import subprocess

PRIVATE_SUFFIXES={'.db','.sqlite','.sqlite3','.dpapi','.pem','.key','.pfx','.log','.zip'}
PRIVATE_NAMES={'model2_portfolio_risk_report.md','model2_spy_benchmark.csv','secrets.toml','.env'}
PATTERNS=[rb'sk-proj-[A-Za-z0-9_-]{30,}',rb'(?<![\w-])sk-[A-Za-z0-9_-]{30,}',rb'gh[pousr]_[A-Za-z0-9]{30,}',rb'github_pat_[A-Za-z0-9_]{30,}',rb'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----',rb'AKIA[0-9A-Z]{16}']


def findings(path,blob):
    p=PurePosixPath(path); name=p.name.lower()
    if p.suffix.lower() in PRIVATE_SUFFIXES or name in PRIVATE_NAMES or name.startswith('.env.') and name!='.env.example' or 'logs' in p.parts or 'shadow_research' in p.parts or (name.startswith('shadow-') and name.endswith('.json')):
        return 'Private-file pattern'
    if any(re.search(pattern,blob) for pattern in PATTERNS): return 'Potential credential pattern'
    return None


def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--staged',action='store_true',help='Inspect index rather than HEAD'); args=parser.parse_args()
    if args.staged:
        paths=subprocess.check_output(['git','ls-files','-z']).split(b'\0')
    else: paths=subprocess.check_output(['git','ls-tree','-r','--name-only','-z','HEAD']).split(b'\0')
    issues=[]
    for raw in filter(None,paths):
        path=raw.decode('utf-8'); ref=(':' if args.staged else 'HEAD:')+path
        blob=subprocess.check_output(['git','show',ref])
        issue=findings(path,blob)
        if issue: issues.append((path,issue))
    for path,issue in issues: print(f'{issue}: {path}')
    if issues: raise SystemExit('Review flagged paths before publishing. No credential values displayed.')
    print('Tracked tree passed basic private-file and credential-pattern checks. History and external services not audited.')

if __name__=='__main__': main()
