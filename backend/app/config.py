from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, env_file_encoding="utf-8")

    app_name: str = "Kraken Profit Pilot"
    env: str = "development"
    trading_mode: str = "paper"
    live_trading: bool = False
    allow_market_orders: bool = False
    strategy_mode: str = "hybrid"
    kraken_api_key: str = ""
    kraken_api_secret: str = ""
    base_currency: str = "USD"
    pairs: str = "BTC/USD,ETH/USD,SOL/USD"
    trade_all_kraken_usd_pairs: bool = False
    include_kraken_forex_pairs: bool = False
    kraken_pair_scan_limit: int = 0
    arbitrage_enabled: bool = True
    arbitrage_execute_live: bool = False
    arbitrage_assets: str = "USD,BTC,ETH,SOL,USDT,USDC"
    arbitrage_start_asset: str = "USD"
    arbitrage_start_amount: float = 10.0
    arbitrage_compound_sizing: bool = True
    arbitrage_capital_pct: float = 15.0
    arbitrage_max_start_amount: float = 25.0
    arbitrage_min_profit_pct: float = 0.75
    arbitrage_taker_fee_pct: float = 0.26
    arbitrage_slippage_buffer_pct: float = 0.10
    arbitrage_max_spread_pct: float = 1.0
    arbitrage_pair_scan_limit: int = 150
    arbitrage_cooldown_seconds: int = 30
    arbitrage_depth_verify_live: bool = True
    copy_trade_signals_file: str = "copy_trade_signals.json"
    copy_trade_source: str = "file"
    copy_trade_min_confidence: float = 0.75
    copy_trade_scale_pct: float = 10.0
    copy_trade_max_notional_usd: float = 25.0
    copy_trade_future_fun_source_notional: float = 100.0
    loop_seconds: int = 3
    paper_starting_balance: float = 1000
    session_profit_target_pct: float = 1.0
    daily_profit_target_pct: float = 2.0
    max_session_loss_pct: float = 1.0
    max_daily_loss_pct: float = 2.0
    max_single_order_pct: float = 5.0
    max_position_per_coin_pct: float = 25.0
    max_total_exposure_pct: float = 60.0
    max_consecutive_losses: int = 4
    portfolio_builder_mode: bool = False
    quick_take_profit_pct: float = 0.7
    quick_stop_loss_pct: float = -0.9
    quick_min_hold_seconds: int = 90
    live_order_notional_usd: float = 1.0
    max_open_positions: int = 8
    max_entry_spread_pct: float = 0.45
    min_24h_volume_usd: float = 10000.0
    min_position_value_usd: float = 0.25
    x_signals_enabled: bool = True
    x_provider: str = "mock"
    x_username: str = ""
    x_email: str = ""
    x_password: str = ""
    x_cookies_file: str = "x_cookies.json"
    x_bridge_token: str = ""
    social_signal_watchlist_limit: int = 12
    future_fun_url: str = "https://www.future.fun/"
    future_fun_wallets_url: str = ""
    future_fun_wallets_file: str = ""
    future_fun_positions_file: str = "future_fun_positions.json"
    future_fun_markets_file: str = "future_fun_markets.json"
    future_fun_cookies_file: str = "future_fun_cookies.json"
    future_fun_min_wallet_score: float = 65.0
    future_fun_min_confirming_wallets: int = 2
    future_fun_allow_wallet_quality_confirmation: bool = True
    enable_self_improvement: bool = True
    auto_promote_strategies: bool = False

    # ------------------------------------------------------------------
    # CCXT – universal exchange market data layer
    # ------------------------------------------------------------------
    ccxt_exchange: str = "kraken"
    ccxt_api_key: str = ""
    ccxt_api_secret: str = ""
    ccxt_load_markets: bool = True
    # market_data_source: kraken (default custom REST) | ccxt | coinapi
    market_data_source: str = "kraken"

    # ------------------------------------------------------------------
    # CoinAPI – institutional tick-level data
    # ------------------------------------------------------------------
    coinapi_key: str = ""
    coinapi_exchange_id: str = "KRAKEN"

    # ------------------------------------------------------------------
    # Hummingbot Gateway
    # ------------------------------------------------------------------
    hummingbot_enabled: bool = False
    hummingbot_host: str = "localhost"
    hummingbot_port: int = 15888
    hummingbot_password: str = ""

    # ------------------------------------------------------------------
    # CoinStats – multi-chain portfolio aggregation
    # ------------------------------------------------------------------
    coinstats_api_key: str = ""

    # ------------------------------------------------------------------
    # API authentication
    # ------------------------------------------------------------------
    # Set a non-empty value to require "Authorization: Bearer <token>" on all
    # mutating endpoints and the WebSocket. When empty, auth is skipped
    # (suitable for localhost-only deployments behind a firewall).
    api_secret_key: str = ""

    @property
    def pair_list(self) -> list[str]:
        return [p.strip() for p in self.pairs.split(",") if p.strip()]

    @property
    def arbitrage_asset_list(self) -> list[str]:
        return [asset.strip().upper() for asset in self.arbitrage_assets.split(",") if asset.strip()]

    @property
    def live_enabled(self) -> bool:
        return self.trading_mode.lower() == "live" and self.live_trading is True


@lru_cache
def get_settings() -> Settings:
    return Settings()
