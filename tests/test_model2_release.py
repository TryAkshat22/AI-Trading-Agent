import pytest
from datetime import datetime,timezone
from model2_intelligence import usage
from model2_intelligence.service import Intelligence

def test_limits(tmp_path,monkeypatch):
    monkeypatch.setenv('MODEL2_WEB_MODE','local'); monkeypatch.delenv('MODEL2_PUBLIC_DEMO',raising=False)
    p=tmp_path/'usage.db'; now=datetime(2026,11,28,tzinfo=timezone.utc)
    for _ in range(30): usage.reserve(p,now)
    with pytest.raises(usage.BudgetExceeded): usage.reserve(p,now)
    assert usage.summary(p,now)['today']==30
    assert usage.summary(p,now)['reserved_usd']==.12
    for day in range(1,9):
        for _ in range(27): usage.reserve(p,now.replace(day=day))
    for _ in range(4): usage.reserve(p,now.replace(day=9))
    with pytest.raises(usage.BudgetExceeded): usage.reserve(p,now.replace(day=9))
    assert usage.summary(p,now)['reserved_usd']==1
    usage.reserve(p,now.replace(month=12,day=1))

def test_public_denies_hosted_and_private_data(tmp_path,monkeypatch):
    monkeypatch.setenv('MODEL2_PUBLIC_DEMO','1'); monkeypatch.setenv('MODEL2_WEB_MODE','local'); monkeypatch.setenv('MODEL2_PERFORMANCE_DB','private.db')
    with pytest.raises(usage.BudgetExceeded): usage.reserve(tmp_path/'usage.db')
    assert not (tmp_path/'usage.db').exists()
    s=Intelligence.from_env(); assert s.mode=='demo' and s.path is None and s.get_portfolio()['synthetic']

def test_usage_estimate(tmp_path,monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setenv('MODEL2_WEB_MODE','local'); monkeypatch.delenv('MODEL2_PUBLIC_DEMO',raising=False)
    p=tmp_path/'usage.db'; t=usage.reserve(p); usage.finish(t,SimpleNamespace(input_tokens=1500,output_tokens=300),p)
    r=usage.summary(p); assert r['estimated_usd']==.000675 and r['unknown_attempts']==0
