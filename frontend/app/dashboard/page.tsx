"use client";
import { AppShell } from "@/components/app-shell";
import { ArbitragePanel } from "@/components/arbitrage-panel";
import { BotExplanationCard } from "@/components/bot-explanation-card";
import { MetricCard } from "@/components/metric-card";
import { OpportunityTable } from "@/components/opportunity-table";
import { ProfitProgressBar } from "@/components/profit-progress-bar";
import { SessionModeBadge } from "@/components/session-mode-badge";
import { SignalCard } from "@/components/signal-card";
import { StatusCard } from "@/components/status-card";
import { TradingChart } from "@/components/trading-chart";
import { AiAnalystPanel } from "@/components/ai-analyst-panel";
import { Card } from "@/components/ui/card";
import { useAppStore } from "@/lib/store";
import { money } from "@/lib/format";

export default function DashboardPage() {
  const snapshot = useAppStore((s) => s.snapshot);
  const session = snapshot.session;
  const pnl = (session?.current_equity ?? 1000) - (session?.start_equity ?? 1000);
  const pnlPct = session?.start_equity ? (pnl / session.start_equity) * 100 : 0;
  const accountValue = snapshot.account?.availableBalance ?? session?.current_equity;
  const sessionDetail = snapshot.mode === "live"
    ? `Live session ${pnlPct.toFixed(2)}% from ${money(session?.start_equity ?? 0)} start`
    : "Paper session P/L";
  return (
    <AppShell>
      <section className="space-y-5 p-5">
        {snapshot.mode === "live" && (
          <div className="rounded-2xl border border-danger bg-danger/15 p-4 font-bold text-danger">
            LIVE MODE: real Kraken orders are enabled by backend environment variables.
          </div>
        )}
        <div className="grid gap-4 xl:grid-cols-4">
          <MetricCard label="Live Session P/L" value={money(pnl)} detail={sessionDetail} tone={pnl < 0 ? "danger" : "profit"} />
          <MetricCard label="Account Equity" value={money(accountValue ?? 0)} detail={snapshot.account?.source ?? snapshot.krakenStatus} tone={pnl < 0 ? "caution" : "profit"} />
          <Card>
            <div className="mb-4 flex justify-between"><span className="font-bold">Session</span><SessionModeBadge mode={session?.mode} /></div>
            <ProfitProgressBar start={session?.start_equity} current={session?.current_equity} />
          </Card>
          <StatusCard
            title="Safety Status"
            status={snapshot.emergencyStop ? "stopped" : session?.mode === "danger_pause" ? "paused" : "protected"}
            body={session?.mode === "danger_pause" ? "Session loss protection is active. The bot is waiting instead of forcing new trades." : "Live orders require env confirmation, risk approval, session approval, profit threshold, and no X risk alert."}
          />
        </div>
        <div className="grid gap-5 xl:grid-cols-[1fr_1.35fr]"><BotExplanationCard reason={snapshot.decision?.reason} /><TradingChart tickers={snapshot.tickers} /></div>
        <ArbitragePanel arbitrage={snapshot.arbitrage} />
        <div className="grid gap-5 xl:grid-cols-[1.4fr_.8fr]"><OpportunityTable rows={snapshot.opportunities} /><div className="grid gap-4">{(snapshot.signals ?? []).slice(0, 3).map((s) => <SignalCard key={s.pair} signal={s} />)}</div></div>
        <AiAnalystPanel />
      </section>
    </AppShell>
  );
}
