from app.strategy.modes import StrategyMode


def test_grid_mode_runs_grid_only():
    mode = StrategyMode("grid")

    assert mode.grid_enabled is True
    assert mode.arbitrage_enabled is False
    assert mode.label == "grid"


def test_arbitrage_mode_runs_arbitrage_only():
    mode = StrategyMode("arbitrage")

    assert mode.grid_enabled is False
    assert mode.arbitrage_enabled is True
    assert mode.label == "arbitrage"


def test_hybrid_mode_runs_grid_and_arbitrage():
    mode = StrategyMode("hybrid")

    assert mode.grid_enabled is True
    assert mode.arbitrage_enabled is True
    assert mode.copy_trade_enabled is False
    assert mode.label == "hybrid"


def test_copy_trade_mode_runs_copy_trade_only():
    mode = StrategyMode("copy_trade")

    assert mode.grid_enabled is False
    assert mode.arbitrage_enabled is False
    assert mode.copy_trade_enabled is True
    assert mode.label == "copy_trade"


def test_unknown_mode_falls_back_to_hybrid():
    mode = StrategyMode("surprise")

    assert mode.grid_enabled is True
    assert mode.arbitrage_enabled is True
    assert mode.label == "hybrid"
