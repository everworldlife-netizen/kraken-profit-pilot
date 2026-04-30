from app.config import Settings
from app.core.safety import SafetyState
from app.strategy.risk_manager import RiskManager


def approve(manager, **kw):
    defaults = dict(pair="BTC/USD", side="buy", mode="paper", profit_score=80, x_signal={"risk_alert": False}, regime={"label": "uptrend"}, session_mode="profit_hunt", live_order=False)
    defaults.update(kw)
    return manager.approve_order(**defaults)


def test_blocks_emergency_stop():
    SafetyState.emergency_stop = True
    ok, reason = approve(RiskManager(Settings()))
    SafetyState.emergency_stop = False
    assert not ok
    assert "emergency" in reason


def test_blocks_daily_loss():
    manager = RiskManager(Settings(max_daily_loss_pct=2))
    manager.daily_loss_pct = -2
    assert not approve(manager)[0]


def test_blocks_session_loss():
    manager = RiskManager(Settings(max_session_loss_pct=1))
    manager.session_loss_pct = -1
    assert not approve(manager)[0]


def test_blocks_exposure():
    manager = RiskManager(Settings(max_total_exposure_pct=60))
    manager.total_exposure_pct = 60
    assert not approve(manager)[0]


def test_blocks_live_order_if_live_trading_false():
    manager = RiskManager(Settings(trading_mode="live", live_trading=False))
    ok, reason = approve(manager, live_order=True)
    assert not ok
    assert "LIVE_TRADING=true" in reason
