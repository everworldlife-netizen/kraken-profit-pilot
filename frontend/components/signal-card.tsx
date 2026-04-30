import type { XSignal } from "@/lib/types";
import { Card } from "./ui/card";
import { Badge } from "./ui/badge";

export function SignalCard({ signal }: { signal: XSignal }) {
  return <Card><div className="flex items-center justify-between"><h3 className="font-bold">{signal.pair}</h3><Badge tone={signal.risk_alert ? "danger" : signal.score >= 70 ? "profit" : "caution"}>{signal.state}</Badge></div><div className="mt-4 text-3xl font-black">{signal.score.toFixed(0)}</div><p className="mt-2 text-sm text-zinc-400">{signal.reason}</p></Card>;
}
