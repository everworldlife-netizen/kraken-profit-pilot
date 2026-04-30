import { Card } from "./ui/card";
import { Badge } from "./ui/badge";

export function RiskControlPanel() {
  const rows = ["Live trading requires backend .env", "Emergency stop always visible", "Leverage disabled", "Futures disabled", "Withdrawals disabled", "X risk alerts block new buys"];
  return <Card><h2 className="mb-4 font-bold">Safety Controls</h2><div className="grid gap-3">{rows.map((row) => <div key={row} className="flex items-center justify-between rounded-xl bg-zinc-950 p-3 text-sm"><span>{row}</span><Badge tone="profit">enforced</Badge></div>)}</div></Card>;
}
