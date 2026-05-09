"use client";
import { AppShell } from "@/components/app-shell";
import { AiAnalystPanel } from "@/components/ai-analyst-panel";

export default function AiPage() {
  return (
    <AppShell>
      <section className="flex h-[calc(100vh-64px)] flex-col gap-5 p-5">
        <div>
          <h1 className="text-xl font-bold text-zinc-100">AI Analyst</h1>
          <p className="mt-1 text-sm text-zinc-500">
            Powered by Claude. Ask about market conditions, signals, arbitrage routes, or risk state. Nothing here constitutes investment advice.
          </p>
        </div>
        <div className="flex-1 overflow-hidden">
          <AiAnalystPanel />
        </div>
      </section>
    </AppShell>
  );
}
