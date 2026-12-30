import pytest
from app.training.rules import bounds, standard


@pytest.mark.parametrize("title,view,expected",[
    ("政治局部署稳市机制","中国市场",(5,5)),
    ("财政部年度财政政策","中国市场",(4,5)),
    ("工信部部长会见代表","中国市场",(1,2)),
    ("摩根大通预计美联储加息","美股",(1,3)),
    ("小公司回购股份","中国市场",(1,1)),
    ("美联储利率决议","美股",(5,5)),
    ("收盘综述","美股",(1,1)),
])
def test_rubric(title,view,expected):
    assert bounds(title,view,True)[:2]==expected
    assert "不要的新闻" in standard(view)


def test_signal_in_market_wrap():
    assert bounds("美联储12月降息概率为78%","美股")[0]==3
    assert bounds("盘前聚焦美光回购计划","美股")[0]==3
