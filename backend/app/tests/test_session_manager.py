from app.strategy.session_manager import SessionManager


def test_starts_in_profit_hunt():
    assert SessionManager(1000).state.mode == "profit_hunt"


def test_switches_to_lock_gains_when_target_hit():
    manager = SessionManager(1000, target_pct=1)
    assert manager.update(1011).mode == "lock_gains"


def test_switches_to_danger_pause_when_loss_hit():
    manager = SessionManager(1000, max_session_loss_pct=1)
    assert manager.update(989).mode == "danger_pause"


def test_stops_when_locked_profit_floor_breaks():
    manager = SessionManager(1000, target_pct=1)
    manager.update(1011)
    assert manager.update(1001).mode == "stopped"
