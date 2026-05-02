from app.config import Settings
from app.core.safety import SafetyState


class RiskManager:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.consecutive_losses = 0
        self.daily_loss_pct = 0.0
        self.session_loss_pct = 0.0
        self.total_exposure_pct = 0.0
        self.pair_exposure_pct: dict[str, float] = {}

    def approve_order(self, *, pair: str, side: str, mode: str, profit_score: float, x_signal: dict, regime: dict, session_mode: str, live_order: bool) -> tuple[bool, str]:
        if SafetyState.emergency_stop:
            return False, "Blocked because emergency stop is active."
        if live_order and not self.settings.live_enabled:
            return False, "Blocked because live mode is not enabled. TRADING_MODE=live and LIVE_TRADING=true are both required."
        if live_order and (not self.settings.kraken_api_key or not self.settings.kraken_api_secret):
            return False, "Blocked because Kraken API keys are missing in live mode."
        if self.daily_loss_pct <= -self.settings.max_daily_loss_pct:
            return False, "Blocked because daily loss limit was hit."
        if self.session_loss_pct <= -self.settings.max_session_loss_pct:
            return False, "Blocked because session loss limit was hit."
        if self.total_exposure_pct >= self.settings.max_total_exposure_pct:
            return False, "Blocked because total exposure is too high."
        if self.pair_exposure_pct.get(pair, 0) >= self.settings.max_position_per_coin_pct:
            return False, "Blocked because coin exposure is too high."
        if self.consecutive_losses >= self.settings.max_consecutive_losses:
            return False, "Blocked because consecutive losses limit was hit."
        if side == "buy" and self.settings.x_provider == "future_fun" and (not x_signal or x_signal.get("provider_mock", True)):
            return False, "Blocked because Future.fun wallet confirmation is not available for this pair yet."
        if side == "buy" and x_signal.get("risk_alert"):
            return False, "Blocked because X risk alert is active."
        if regime.get("label") == "danger":
            return False, "Blocked because market regime is danger."
        if side == "buy" and profit_score < 65:
            return False, "Blocked because profit score is below threshold."
        if session_mode in {"danger_pause", "stopped"}:
            return False, "Blocked because session loss protection is active."
        return True, "Risk manager approves the trade."
