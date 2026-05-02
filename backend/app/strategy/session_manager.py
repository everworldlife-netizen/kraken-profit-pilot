from dataclasses import dataclass


@dataclass
class SessionState:
    start_equity: float
    current_equity: float
    realized_pnl: float = 0
    unrealized_pnl: float = 0
    mode: str = "profit_hunt"
    locked_floor: float | None = None


class SessionManager:
    def __init__(self, start_equity: float, target_pct: float = 1, daily_target_pct: float = 2, max_session_loss_pct: float = 1, max_daily_loss_pct: float = 2):
        self.target_pct = target_pct
        self.daily_target_pct = daily_target_pct
        self.max_session_loss_pct = max_session_loss_pct
        self.max_daily_loss_pct = max_daily_loss_pct
        self.state = SessionState(start_equity=start_equity, current_equity=start_equity)

    def update(self, current_equity: float, daily_pnl_pct: float = 0) -> SessionState:
        self.state.current_equity = current_equity
        session_pct = ((current_equity / self.state.start_equity) - 1) * 100
        self.state.realized_pnl = current_equity - self.state.start_equity
        self.state.unrealized_pnl = 0
        if self.state.mode == "lock_gains" and self.state.locked_floor is not None and current_equity < self.state.locked_floor:
            self.state.mode = "stopped"
        elif daily_pnl_pct <= -self.max_daily_loss_pct:
            self.state.mode = "stopped"
        elif session_pct <= -self.max_session_loss_pct:
            self.state.mode = "danger_pause"
        elif session_pct >= self.target_pct and self.state.mode == "profit_hunt":
            self.state.mode = "lock_gains"
            self.state.locked_floor = self.state.start_equity * (1 + (self.target_pct * 0.45) / 100)
        return self.state

    def approves_new_trade(self) -> tuple[bool, str]:
        if self.state.mode in {"danger_pause", "stopped"}:
            return False, f"Blocked because session mode is {self.state.mode}."
        return True, "Session manager approves the trade."
