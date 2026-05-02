import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class CopyTradeSignal:
    pair: str
    side: str
    source_notional: float
    confidence: float
    trader: str = "unknown"
    reason: str = ""


def copy_trade_notional(*, source_notional: float, scale_pct: float, max_notional: float, available_cash: float) -> float:
    scaled = max(0.0, source_notional) * max(0.0, scale_pct) / 100.0
    if max_notional > 0:
        scaled = min(scaled, max_notional)
    return min(scaled, max(0.0, available_cash))


def choose_copy_trade_candidate(signals: list[CopyTradeSignal], *, min_confidence: float) -> CopyTradeSignal | None:
    candidates = [
        signal for signal in signals
        if signal.side.lower() == "buy" and signal.confidence >= min_confidence and signal.source_notional > 0
    ]
    candidates.sort(key=lambda item: (item.confidence, item.source_notional), reverse=True)
    return candidates[0] if candidates else None


def future_fun_edges_to_copy_signals(
    pair_edges: dict[str, dict[str, Any]],
    *,
    min_confirming_wallets: int,
    default_source_notional: float,
) -> list[CopyTradeSignal]:
    signals: list[CopyTradeSignal] = []
    for pair, edge in pair_edges.items():
        confirmations = edge.get("confirmations", [])
        exits = edge.get("exits", [])
        risks = edge.get("risks", [])
        if risks or len(confirmations) < min_confirming_wallets or len(exits) >= len(confirmations):
            continue
        avg_score = sum(float(item.get("score", 0) or 0) for item in confirmations) / len(confirmations)
        confidence = round(max(0.0, min(1.0, avg_score / 100.0)), 4)
        confirming_wallets = ", ".join(str(item.get("wallet", "unknown")) for item in confirmations[:3])
        signals.append(
            CopyTradeSignal(
                pair=pair,
                side="buy",
                source_notional=default_source_notional,
                confidence=confidence,
                trader="future_fun_wallet_cluster",
                reason=(
                    f"Future.fun wallet intelligence copy signal: {len(confirmations)} confirming "
                    f"wallet(s), {len(exits)} exit signal(s). Wallets: {confirming_wallets}."
                ),
            )
        )
    signals.sort(key=lambda item: (item.confidence, item.source_notional), reverse=True)
    return signals


def load_copy_trade_signals(path: str | Path) -> list[CopyTradeSignal]:
    source = Path(path)
    if not source.exists():
        return []
    payload = json.loads(source.read_text(encoding="utf-8"))
    raw_items = payload if isinstance(payload, list) else payload.get("signals", [])
    return [_parse_signal(item) for item in raw_items if isinstance(item, dict)]


def _parse_signal(item: dict[str, Any]) -> CopyTradeSignal:
    return CopyTradeSignal(
        pair=str(item.get("pair", "")).upper(),
        side=str(item.get("side", "buy")).lower(),
        source_notional=float(item.get("source_notional", item.get("notional", 0)) or 0),
        confidence=float(item.get("confidence", 0) or 0),
        trader=str(item.get("trader", item.get("source", "unknown"))),
        reason=str(item.get("reason", "")),
    )
