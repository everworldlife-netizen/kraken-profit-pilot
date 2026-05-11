"""
Freqtrade backtesting bridge.

Freqtrade is the premier Python crypto trading bot with a rigorous, ML-compatible
backtesting engine. This bridge translates the bot's strategy parameters (grid
levels, indicators, profit targets) into a Freqtrade-compatible strategy file,
generates a Freqtrade config JSON, and runs backtesting via subprocess.

This lets you validate every parameter mutation from the LearningEngine against
years of historical data before any capital is committed.

Prerequisites:
  pip install freqtrade  (or: pip install -e git+https://github.com/freqtrade/freqtrade.git)

Usage via API: POST /api/backtest/run
"""

from __future__ import annotations

import asyncio
import json
import logging
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_STRATEGY_TEMPLATE = '''
from freqtrade.strategy import IStrategy, DecimalParameter, IntParameter
from pandas import DataFrame
import pandas_ta as ta


class KrakenProfitPilotStrategy(IStrategy):
    """
    Auto-generated Freqtrade strategy from Kraken Profit Pilot parameters.
    Generated: {generated_at}
    """

    INTERFACE_VERSION = 3
    timeframe = "{timeframe}"
    can_short = False
    minimal_roi = {minimal_roi}
    stoploss = {stoploss}
    trailing_stop = False

    # Indicator parameters (mirroring LearningEngine candidates)
    buy_ema_fast = IntParameter(10, 30, default={ema_fast}, space="buy")
    buy_ema_slow = IntParameter(40, 70, default={ema_slow}, space="buy")
    buy_rsi_threshold = DecimalParameter(25.0, 45.0, default={rsi_threshold}, space="buy")
    sell_rsi_threshold = DecimalParameter(60.0, 80.0, default={sell_rsi_threshold}, space="sell")

    def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        for val in self.buy_ema_fast.range:
            dataframe[f"ema_{{val}}"] = ta.ema(dataframe["close"], length=val)
        for val in self.buy_ema_slow.range:
            dataframe[f"ema_{{val}}"] = ta.ema(dataframe["close"], length=val)
        dataframe["rsi"] = ta.rsi(dataframe["close"], length=14)
        return dataframe

    def populate_entry_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        fast_col = f"ema_{{self.buy_ema_fast.value}}"
        slow_col = f"ema_{{self.buy_ema_slow.value}}"
        dataframe.loc[
            (
                (dataframe[fast_col] > dataframe[slow_col])
                & (dataframe["rsi"] < self.buy_rsi_threshold.value)
                & (dataframe["volume"] > 0)
            ),
            "enter_long",
        ] = 1
        return dataframe

    def populate_exit_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        fast_col = f"ema_{{self.buy_ema_fast.value}}"
        slow_col = f"ema_{{self.buy_ema_slow.value}}"
        dataframe.loc[
            (
                (dataframe[fast_col] < dataframe[slow_col])
                | (dataframe["rsi"] > self.sell_rsi_threshold.value)
            ),
            "exit_long",
        ] = 1
        return dataframe
'''


def _build_freqtrade_config(
    pairs: list[str],
    timeframe: str,
    stake_amount: float,
    max_open_trades: int,
    exchange: str,
    api_key: str,
    api_secret: str,
    data_dir: str,
    results_dir: str,
    timerange: str,
) -> dict:
    return {
        "max_open_trades": max_open_trades,
        "stake_currency": "USDT",
        "stake_amount": stake_amount,
        "tradable_balance_ratio": 0.99,
        "fiat_display_currency": "USD",
        "dry_run": True,
        "cancel_open_orders_on_exit": True,
        "trading_mode": "spot",
        "margin_mode": "",
        "unfilledtimeout": {"entry": 10, "exit": 10, "exit_timeout_count": 0, "unit": "minutes"},
        "entry_pricing": {"price_side": "same", "use_order_book": True, "order_book_top": 1, "price_last_balance": 0.0, "check_depth_of_market": {"enabled": False, "bids_to_ask_delta": 1}},
        "exit_pricing": {"price_side": "same", "use_order_book": True, "order_book_top": 1},
        "exchange": {
            "name": exchange,
            "key": api_key or "",
            "secret": api_secret or "",
            "ccxt_config": {},
            "ccxt_async_config": {},
            "pair_whitelist": [p.replace("/", "/") for p in pairs],
            "pair_blacklist": [],
        },
        "pairlists": [{"method": "StaticPairList"}],
        "datadir": data_dir,
        "user_data_dir": results_dir,
        "timerange": timerange,
        "timeframe": timeframe,
        "strategy": "KrakenProfitPilotStrategy",
    }


def _generate_strategy_file(params: dict) -> str:
    return _STRATEGY_TEMPLATE.format(
        generated_at=datetime.now(timezone.utc).isoformat(),
        timeframe=params.get("timeframe", "5m"),
        minimal_roi=json.dumps(params.get("minimal_roi", {"60": 0.01, "30": 0.02, "0": 0.04})),
        stoploss=params.get("stoploss", -0.10),
        ema_fast=params.get("ema_fast", 20),
        ema_slow=params.get("ema_slow", 50),
        rsi_threshold=params.get("rsi_threshold", 35.0),
        sell_rsi_threshold=params.get("sell_rsi_threshold", 70.0),
    )


class FreqtradeBacktestResult:
    def __init__(self, raw: dict, stdout: str, stderr: str, returncode: int) -> None:
        self.raw = raw
        self.stdout = stdout
        self.stderr = stderr
        self.returncode = returncode
        self.success = returncode == 0

    def summary(self) -> dict:
        stats = self.raw.get("strategy", {})
        if not stats:
            # Freqtrade outputs nested per-strategy keys
            for key, val in self.raw.items():
                if isinstance(val, dict) and "profit_factor" in val:
                    stats = val
                    break
        return {
            "success": self.success,
            "profit_factor": stats.get("profit_factor"),
            "win_rate": stats.get("wins", 0) / max(stats.get("total_trades", 1), 1),
            "total_trades": stats.get("total_trades"),
            "profit_pct": stats.get("profit_total_abs"),
            "drawdown_pct": stats.get("max_drawdown_account"),
            "duration_avg": stats.get("holding_avg"),
            "stderr_excerpt": self.stderr[-500:] if self.stderr else "",
        }


class FreqtradeBacktestBridge:
    """
    Generates Freqtrade config + strategy files, downloads OHLCV data,
    runs freqtrade backtesting, and returns structured results.
    """

    def __init__(
        self,
        pairs: list[str],
        exchange: str = "kraken",
        api_key: str = "",
        api_secret: str = "",
    ) -> None:
        self.pairs = pairs
        self.exchange = exchange
        self.api_key = api_key
        self.api_secret = api_secret

    async def run(
        self,
        params: dict | None = None,
        timeframe: str = "5m",
        days: int = 30,
        stake_amount: float = 10.0,
        max_open_trades: int = 8,
    ) -> FreqtradeBacktestResult:
        """
        Run a full Freqtrade backtest asynchronously.
        params: strategy parameter overrides (ema_fast, ema_slow, rsi_threshold, etc.)
        Returns FreqtradeBacktestResult with .summary() and raw output.
        """
        params = params or {}
        params.setdefault("timeframe", timeframe)

        end = datetime.now(timezone.utc)
        start = end - timedelta(days=days)
        timerange = f"{start.strftime('%Y%m%d')}-{end.strftime('%Y%m%d')}"

        return await asyncio.to_thread(
            self._run_sync,
            params=params,
            timeframe=timeframe,
            timerange=timerange,
            stake_amount=stake_amount,
            max_open_trades=max_open_trades,
        )

    def _run_sync(
        self,
        params: dict,
        timeframe: str,
        timerange: str,
        stake_amount: float,
        max_open_trades: int,
    ) -> FreqtradeBacktestResult:
        with tempfile.TemporaryDirectory(prefix="kpp_freqtrade_") as tmpdir:
            tmp = Path(tmpdir)
            strategies_dir = tmp / "strategies"
            strategies_dir.mkdir()
            data_dir = tmp / "data"
            data_dir.mkdir()
            results_dir = tmp / "user_data"
            results_dir.mkdir()
            results_file = results_dir / "backtest_results.json"

            # Write strategy file
            strategy_code = _generate_strategy_file(params)
            (strategies_dir / "KrakenProfitPilotStrategy.py").write_text(strategy_code)

            # Write config
            config = _build_freqtrade_config(
                pairs=self.pairs,
                timeframe=timeframe,
                stake_amount=stake_amount,
                max_open_trades=max_open_trades,
                exchange=self.exchange,
                api_key=self.api_key,
                api_secret=self.api_secret,
                data_dir=str(data_dir),
                results_dir=str(results_dir),
                timerange=timerange,
            )
            config_path = tmp / "config.json"
            config_path.write_text(json.dumps(config, indent=2))

            freqtrade_bin = _find_freqtrade()
            if not freqtrade_bin:
                return FreqtradeBacktestResult(
                    raw={},
                    stdout="",
                    stderr="freqtrade is not installed. Run: pip install freqtrade",
                    returncode=1,
                )

            # Download historical data first
            dl_proc = subprocess.run(
                [
                    freqtrade_bin, "download-data",
                    "--config", str(config_path),
                    "--strategy-path", str(strategies_dir),
                    "--timeframe", timeframe,
                    "--timerange", timerange,
                ],
                capture_output=True, text=True, timeout=120,
            )
            if dl_proc.returncode != 0:
                logger.warning("freqtrade download-data failed:\n%s", dl_proc.stderr)

            # Run backtest
            bt_proc = subprocess.run(
                [
                    freqtrade_bin, "backtesting",
                    "--config", str(config_path),
                    "--strategy", "KrakenProfitPilotStrategy",
                    "--strategy-path", str(strategies_dir),
                    "--timerange", timerange,
                    "--export", "trades",
                    "--export-filename", str(results_file),
                ],
                capture_output=True, text=True, timeout=300,
            )

            raw: dict = {}
            if results_file.exists():
                try:
                    raw = json.loads(results_file.read_text())
                except json.JSONDecodeError:
                    pass

            return FreqtradeBacktestResult(
                raw=raw,
                stdout=bt_proc.stdout,
                stderr=bt_proc.stderr,
                returncode=bt_proc.returncode,
            )


def _find_freqtrade() -> str | None:
    """Locate the freqtrade binary in PATH or current venv."""
    import shutil
    path = shutil.which("freqtrade")
    if path:
        return path
    # Try same venv as Python interpreter
    venv_bin = Path(sys.executable).parent / "freqtrade"
    if venv_bin.exists():
        return str(venv_bin)
    return None


def freqtrade_available() -> bool:
    return _find_freqtrade() is not None
