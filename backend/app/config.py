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
    kraken_api_key: str = ""
    kraken_api_secret: str = ""
    base_currency: str = "USD"
    pairs: str = "BTC/USD,ETH/USD,SOL/USD"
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
    x_signals_enabled: bool = True
    x_provider: str = "mock"
    x_username: str = ""
    x_email: str = ""
    x_password: str = ""
    x_cookies_file: str = "x_cookies.json"
    x_bridge_token: str = ""
    enable_self_improvement: bool = True
    auto_promote_strategies: bool = False

    @property
    def pair_list(self) -> list[str]:
        return [p.strip() for p in self.pairs.split(",") if p.strip()]

    @property
    def live_enabled(self) -> bool:
        return self.trading_mode.lower() == "live" and self.live_trading is True


@lru_cache
def get_settings() -> Settings:
    return Settings()
