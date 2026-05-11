"use client";

import { AppShell } from "@/components/app-shell";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { getAgentHistory, getAgentStatus, startAgents, stopAgents } from "@/lib/api";
import { Bot, Brain, RefreshCw, Square, TrendingUp, Zap } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

type Recommendation = {
  pair: string;
  action: string;
  confidence: number;
  entry_price: number | null;
  stop_loss_pct: number;
  take_profit_pct: number;
  position_size_pct: number;
  timeframe: string;
  reasoning: string;
  signals: Record<string, number>;
  timestamp: number;
};

type Execution = {
  executed: boolean;
  pair: string;
  action: string;
  size_usd?: number;
  price?: number;
  order_id?: string;
  reason: string;
  paper?: boolean;
  timestamp: number;
  recommendation: Recommendation;
};

type AgentStatus = {
  state: string;
  cycle: number;
  last_research_at: number | null;
  last_trade_at: number | null;
  last_recommendation: Recommendation | null;
  last_execution: Execution | null;
  recent_errors: string[];
  started_at: number | null;
  research_interval_seconds: number;
  uptime_seconds: number;
};

function timeAgo(ts: number | null): string {
  if (!ts) return "never";
  const s = Math.floor(Date.now() / 1000 - ts);
  if (s < 60) return `${s}s ago`;
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  return `${Math.floor(s / 3600)}h ago`;
}

function StatBox({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="rounded-xl border border-zinc-800 bg-zinc-900/50 px-4 py-3">
      <div className="text-xs text-zinc-500">{label}</div>
      <div className="mt-1 text-lg font-bold text-white">{value}</div>
      {sub && <div className="text-xs text-zinc-500">{sub}</div>}
    </div>
  );
}

function ActionBadge({ action }: { action: string }) {
  const tone = action === "buy" ? "profit" : action === "sell" ? "danger" : "neutral";
  return <Badge tone={tone}>{action.toUpperCase()}</Badge>;
}

function ConfidenceBar({ value }: { value: number }) {
  const pct = Math.round(value * 100);
  const color = pct >= 65 ? "#35f59d" : pct >= 40 ? "#facc15" : "#71717a";
  return (
    <div className="flex items-center gap-2">
      <div className="h-1.5 w-24 overflow-hidden rounded-full bg-zinc-800">
        <div className="h-full rounded-full transition-all" style={{ width: `${pct}%`, backgroundColor: color }} />
      </div>
      <span className="text-xs text-zinc-400">{pct}%</span>
    </div>
  );
}

function RecommendationCard({ rec }: { rec: Recommendation }) {
  return (
    <div className="rounded-xl border border-zinc-800 bg-zinc-900/40 p-4 space-y-3">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <span className="font-bold text-white">{rec.pair}</span>
          <ActionBadge action={rec.action} />
          <Badge tone="neutral">{rec.timeframe}</Badge>
        </div>
        <span className="text-xs text-zinc-500">{timeAgo(rec.timestamp)}</span>
      </div>
      <ConfidenceBar value={rec.confidence} />
      <p className="text-sm text-zinc-300">{rec.reasoning}</p>
      {Object.keys(rec.signals).length > 0 && (
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
          {Object.entries(rec.signals).map(([k, v]) => (
            <div key={k} className="rounded bg-zinc-800/60 px-2 py-1">
              <div className="text-xs text-zinc-500">{k.replace(/_/g, " ")}</div>
              <div className="text-xs font-mono text-zinc-200">{typeof v === "number" ? v.toFixed(3) : v}</div>
            </div>
          ))}
        </div>
      )}
      {rec.entry_price && (
        <div className="flex gap-4 text-xs text-zinc-400">
          <span>Entry: <span className="text-white">${rec.entry_price.toLocaleString()}</span></span>
          <span>SL: <span className="text-danger">{rec.stop_loss_pct}%</span></span>
          <span>TP: <span className="text-profit">{rec.take_profit_pct}%</span></span>
          <span>Size: <span className="text-white">{rec.position_size_pct.toFixed(1)}%</span></span>
        </div>
      )}
    </div>
  );
}

function ExecutionRow({ ex }: { ex: Execution }) {
  return (
    <div className="flex items-start justify-between gap-3 border-b border-zinc-800/60 py-3 last:border-0">
      <div className="flex items-center gap-2 min-w-0">
        <span className={`h-2 w-2 rounded-full shrink-0 ${ex.executed ? "bg-profit" : "bg-zinc-600"}`} />
        <span className="font-mono text-sm text-zinc-200">{ex.pair}</span>
        <ActionBadge action={ex.action} />
        {ex.paper && <Badge tone="caution">paper</Badge>}
      </div>
      <div className="text-right shrink-0">
        {ex.executed ? (
          <div className="text-xs text-zinc-300">
            {ex.size_usd != null && <span>${ex.size_usd.toFixed(2)} </span>}
            {ex.price != null && <span>@ ${ex.price.toLocaleString()}</span>}
          </div>
        ) : (
          <div className="text-xs text-zinc-500 max-w-48 truncate">{ex.reason}</div>
        )}
        <div className="text-xs text-zinc-600">{timeAgo(ex.timestamp)}</div>
      </div>
    </div>
  );
}

export default function AgentsPage() {
  const [status, setStatus] = useState<AgentStatus | null>(null);
  const [history, setHistory] = useState<Execution[]>([]);
  const [loading, setLoading] = useState(true);
  const [acting, setActing] = useState(false);
  const [intervalSec, setIntervalSec] = useState(120);

  const refresh = useCallback(async () => {
    try {
      const [s, h] = await Promise.all([getAgentStatus(), getAgentHistory()]);
      setStatus(s);
      setHistory(h.executions ?? []);
    } catch {
      // backend may be starting
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh();
    const id = setInterval(refresh, 5000);
    return () => clearInterval(id);
  }, [refresh]);

  const handleStart = async () => {
    setActing(true);
    await startAgents(intervalSec, true);
    await refresh();
    setActing(false);
  };

  const handleStop = async () => {
    setActing(true);
    await stopAgents();
    await refresh();
    setActing(false);
  };

  const isRunning = status?.state === "running";
  const stateTone = isRunning ? "profit" : status?.state === "error" ? "danger" : "neutral";

  return (
    <AppShell>
      <section className="space-y-5 p-5">
        {/* Header */}
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <Bot size={22} className="text-profit" />
            <h1 className="text-xl font-bold">AI Agents</h1>
            {status && <Badge tone={stateTone}>{status.state}</Badge>}
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={refresh}
              className="rounded-xl border border-zinc-700 p-2 text-zinc-400 hover:text-white"
              title="Refresh"
            >
              <RefreshCw size={15} />
            </button>
            {!isRunning ? (
              <div className="flex items-center gap-2">
                <select
                  value={intervalSec}
                  onChange={(e) => setIntervalSec(Number(e.target.value))}
                  className="rounded-xl border border-zinc-700 bg-zinc-900 px-3 py-2 text-sm text-zinc-300"
                >
                  <option value={60}>Every 1 min</option>
                  <option value={120}>Every 2 min</option>
                  <option value={300}>Every 5 min</option>
                  <option value={600}>Every 10 min</option>
                </select>
                <button
                  onClick={handleStart}
                  disabled={acting}
                  className="flex items-center gap-2 rounded-xl bg-profit px-4 py-2 text-sm font-bold text-black disabled:opacity-50"
                >
                  <Zap size={15} />
                  Start Agents
                </button>
              </div>
            ) : (
              <button
                onClick={handleStop}
                disabled={acting}
                className="flex items-center gap-2 rounded-xl border border-danger px-4 py-2 text-sm font-bold text-danger disabled:opacity-50"
              >
                <Square size={15} />
                Stop
              </button>
            )}
          </div>
        </div>

        {/* Stats row */}
        {status && (
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <StatBox label="Cycles Run" value={String(status.cycle)} />
            <StatBox
              label="Uptime"
              value={status.uptime_seconds > 0 ? `${Math.floor(status.uptime_seconds / 60)}m ${Math.floor(status.uptime_seconds % 60)}s` : "—"}
            />
            <StatBox label="Last Research" value={timeAgo(status.last_research_at)} />
            <StatBox label="Last Trade" value={timeAgo(status.last_trade_at)} />
          </div>
        )}

        <div className="grid gap-5 xl:grid-cols-[1fr_1fr]">
          {/* Research Agent */}
          <Card>
            <div className="mb-4 flex items-center gap-2">
              <Brain size={16} className="text-profit" />
              <span className="font-bold">Research Agent</span>
              <Badge tone="neutral">rule-based</Badge>
            </div>
            {status?.last_recommendation ? (
              <RecommendationCard rec={status.last_recommendation} />
            ) : (
              <div className="rounded-xl border border-zinc-800 bg-zinc-900/40 p-6 text-center text-sm text-zinc-500">
                {loading ? "Loading…" : isRunning ? "Waiting for first analysis cycle…" : "Start the agents to see recommendations."}
              </div>
            )}
            <p className="mt-3 text-xs text-zinc-600">
              Scans 14 Kraken USD pairs · EMA cross · RSI · volume trend · spread filter
            </p>
          </Card>

          {/* Trading Agent */}
          <Card>
            <div className="mb-4 flex items-center gap-2">
              <TrendingUp size={16} className="text-profit" />
              <span className="font-bold">Trading Agent</span>
              <Badge tone="caution">paper</Badge>
            </div>
            {status?.last_execution ? (
              <div className="space-y-3">
                <ExecutionRow ex={status.last_execution} />
                <div className="rounded-xl border border-zinc-800 bg-zinc-900/40 p-3">
                  <div className="text-xs text-zinc-500 mb-1">Execution reason</div>
                  <p className="text-sm text-zinc-300">{status.last_execution.reason ?? "—"}</p>
                </div>
              </div>
            ) : (
              <div className="rounded-xl border border-zinc-800 bg-zinc-900/40 p-6 text-center text-sm text-zinc-500">
                {loading ? "Loading…" : isRunning ? "Waiting for first execution…" : "Start the agents to see executions."}
              </div>
            )}
            <p className="mt-3 text-xs text-zinc-600">
              Confidence ≥ 65% · max 60% capital deployed · limit orders only
            </p>
          </Card>
        </div>

        {/* Errors */}
        {(status?.recent_errors?.length ?? 0) > 0 && (
          <Card className="border-danger/30">
            <div className="mb-3 font-bold text-danger">Recent Errors</div>
            <div className="space-y-1">
              {status!.recent_errors.map((e, i) => (
                <div key={i} className="rounded-lg bg-danger/10 px-3 py-2 font-mono text-xs text-danger/80">{e}</div>
              ))}
            </div>
          </Card>
        )}

        {/* Execution history */}
        <Card>
          <div className="mb-4 flex items-center justify-between">
            <span className="font-bold">Execution History</span>
            <Badge tone="neutral">{history.length} trades</Badge>
          </div>
          {history.length > 0 ? (
            <div className="divide-y divide-zinc-800/0">
              {history.slice(0, 20).map((ex, i) => (
                <ExecutionRow key={i} ex={ex} />
              ))}
            </div>
          ) : (
            <div className="py-6 text-center text-sm text-zinc-500">No executions yet.</div>
          )}
        </Card>
      </section>
    </AppShell>
  );
}
