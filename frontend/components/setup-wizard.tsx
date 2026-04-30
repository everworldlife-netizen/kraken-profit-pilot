import { Card } from "./ui/card";
import { Badge } from "./ui/badge";

const steps = ["Welcome", "Choose Paper Mode", "Connect Kraken API", "Select BTC/ETH/SOL", "Choose risk level", "Enable X signals", "Review safety limits", "Start bot"];
export function SetupWizard() {
  return <Card><h2 className="mb-4 text-2xl font-black">Onboarding</h2><div className="grid gap-3">{steps.map((s, i) => <div key={s} className="flex items-center gap-3 rounded-xl bg-zinc-950 p-3"><Badge tone={i === 1 ? "profit" : "neutral"}>{i + 1}</Badge><span>{s}</span></div>)}</div></Card>;
}
