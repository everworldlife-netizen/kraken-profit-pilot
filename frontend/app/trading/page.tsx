"use client";
import { AppShell } from "@/components/app-shell";
import { OpportunityTable } from "@/components/opportunity-table";
import { TradingChart } from "@/components/trading-chart";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { useAppStore } from "@/lib/store";
import { pct } from "@/lib/format";

export default function TradingPage() {
  const s = useAppStore((x) => x.snapshot);
  return <AppShell><section className="space-y-5 p-5"><TradingChart tickers={s.tickers} /><div className="grid gap-4 lg:grid-cols-3">{(s.tickers ?? []).map(t => <Card key={t.pair}><div className="flex justify-between"><h3 className="font-bold">{t.pair}</h3><Badge>{t.source}</Badge></div><div className="mt-3 text-3xl font-black">${t.last.toFixed(2)}</div><p className="mt-2 text-sm text-zinc-400">Buy/sell gap: {pct(t.spread_pct)}. Advanced metrics are kept behind the opportunity details.</p></Card>)}</div><OpportunityTable rows={s.opportunities} /></section></AppShell>;
}
