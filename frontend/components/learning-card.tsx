import { Card } from "./ui/card";
import { Badge } from "./ui/badge";

export function LearningCard({ strategy }: { strategy: Record<string, unknown> }) {
  return <Card><div className="flex items-center justify-between"><h3 className="font-bold">{String(strategy.version)}</h3><Badge tone={strategy.eligible ? "profit" : "caution"}>{String(strategy.status)}</Badge></div><p className="mt-3 text-sm text-zinc-400">{String(strategy.lesson ?? strategy.reason)}</p><div className="mt-4 grid grid-cols-3 gap-2 text-sm"><span>PF {String(strategy.profit_factor)}</span><span>DD {String(strategy.drawdown)}%</span><span>{String(strategy.shadow_trades)} trades</span></div></Card>;
}
