import { Card } from "./ui/card";
import { Badge } from "./ui/badge";

export function ConfirmLiveDialog() {
  return <Card className="border-danger/50"><Badge tone="danger">Live Mode Warning</Badge><p className="mt-3 text-sm leading-6 text-zinc-300">Live trading only works when the backend has TRADING_MODE=live and LIVE_TRADING=true. Real money can be lost. Never enable withdrawals and never paste keys into the frontend.</p></Card>;
}
