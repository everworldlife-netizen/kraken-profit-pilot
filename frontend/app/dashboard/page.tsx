"use client";
import { AppShell } from "@/components/app-shell";
import { BotExplanationCard } from "@/components/bot-explanation-card";
import { MetricCard } from "@/components/metric-card";
import { OpportunityTable } from "@/components/opportunity-table";
import { ProfitProgressBar } from "@/components/profit-progress-bar";
import { SessionModeBadge } from "@/components/session-mode-badge";
import { SignalCard } from "@/components/signal-card";
import { StatusCard } from "@/components/status-card";
import { TradingChart } from "@/components/trading-chart";
import { Card } from "@/components/ui/card";
import { useAppStore } from "@/lib/store";
import { money } from "@/lib/format";

export default function DashboardPage() {
  const snapshot = useAppStore((s) => s.snapshot);
  const session = snapshot.session;
  const pnl = (session?.current_equity ?? 1000) - (session?.start_equity ?? 1000);
  return <AppShell><section className="space-y-5 p-5">{snapshot.mode === "live" && <div className="rounded-2xl border border-danger bg-danger/15 p-4 font-bold text-danger">LIVE MODE: real Kraken orders are enabled by backend environment variables.</div>}<div className="grid gap-4 xl:grid-cols-4"><MetricCard label="Money Today" value={money(pnl)} detail="Paper P/L unless Live Mode is enabled" tone={pnl < 0 ? "danger" : "profit"} /><MetricCard label="Bot Health" value={snapshot.botStatus ?? "Starting"} detail={snapshot.krakenStatus} /><Card><div className="mb-4 flex justify-between"><span className="font-bold">Session</span><SessionModeBadge mode={session?.mode} /></div><ProfitProgressBar start={session?.start_equity} current={session?.current_equity} /></Card><StatusCard title="Safety Status" status={snapshot.emergencyStop ? "stopped" : "protected"} body="Live orders require env confirmation, risk approval, session approval, profit threshold, and no X risk alert." /></div><div className="grid gap-5 xl:grid-cols-[1fr_1.35fr]"><BotExplanationCard reason={snapshot.decision?.reason} /><TradingChart tickers={snapshot.tickers} /></div><div className="grid gap-5 xl:grid-cols-[1.4fr_.8fr]"><OpportunityTable rows={snapshot.opportunities} /><div className="grid gap-4">{(snapshot.signals ?? []).slice(0, 3).map((s) => <SignalCard key={s.pair} signal={s} />)}</div></div></section></AppShell>;
}
