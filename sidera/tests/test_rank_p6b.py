from datetime import datetime
from types import SimpleNamespace

import pytest
from ops.rank_p6b import DS, LOCAL, prior, split, unique, metrics, fit


def test_strict_prior_and_separate_models():
    f = SimpleNamespace(created_at=10)
    for model in [DS,LOCAL]:
        s = SimpleNamespace(model=model, scored_at=9, importance=3)
        assert prior(f,s) == (model,3)
        for ts in [10,11]:
            s.scored_at = ts
            assert prior(f,s) == (None,None)
    assert prior(f,None) == (None,None)


def test_no_event_leakage():
    rows = [dict(title=t,event=e,key=i,at=datetime(2026,12,i+1)) for i,(t,e) in enumerate([
        ("美国11月PCE",None),("美国11月核心PCE",None),("甲公司财报",3),
        ("乙公司财报",None),("甲公司收入",3),("乙公司财报。",None)])]
    events = list(unique(rows))
    assert events == [rows[0],rows[2],rows[3]]
    train,test = split(events,.7,1)
    assert train[-1]["at"] < test[0]["at"]


def test_missed_important_and_ties():
    pytest.importorskip("scipy")
    rows = [dict(id=i,label="没用",rating=1) for i in range(11)]
    rows[-1].update(label="应该排更前",rating=3)
    assert metrics(rows,[2]*11)["missed"] == 1
    assert metrics(rows,[2]*10+[4])["higher"] == 1


def test_model_does_not_use_exam_labels_or_predictions():
    pytest.importorskip("lightgbm")
    pytest.importorskip("sklearn")
    train = [dict(id=i,view="美股",markets=["美股"],source=i%2,hour=1,watched=False,
                  text=("测试财报" if i%2 else "普通公告"),label=("有用" if i%2 else "没用"),
                  rating=4) for i in range(60)]
    test = [dict(r,prediction=1) for r in train[:6]]
    actual = fit(train,test)
    assert len(set(actual)) > 1
    assert actual == fit(train,[dict(r,label="没用",rating=1,prediction=5) for r in test])
