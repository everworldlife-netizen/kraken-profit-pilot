import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { money, pct } from "@/lib/format";
import type { Snapshot } from "@/lib/types";

export function ArbitragePanel({ arbitrage }: { arbitrage?: Snapshot["arbitrage"] }) {
  const best = arbitrage?.opportunities?.[0];
  const decision = arbitrage?.decision ?? {};
  const action = String(decision.action ?? (arbitrage?.enabled ? "wait" : "disabled"));
  const tone = action === "executed" || action === "candidate" ? "profit" : action === "blocked" ? "danger" : "neutral";

  return (
    <Card>
      <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="font-bold">Triangular Arbitrage</h2>
          <p className="mt-1 text-sm text-zinc-400">
            {String(decision.reason ?? "Waiting for the next Kraken scan.")}
          </p>
        </div>
        <Badge tone={tone}>{action}</Badge>
      </div>

      <div className="grid gap-3 md:grid-cols-4">
        <ArbStat label="Route" value={best?.route_label ?? "No route"} />
        <ArbStat label="Net Edge" value={best ? pct(best.profit_pct) : "0.00%"} tone={best && best.profit_pct > 0 ? "text-profit" : "text-zinc-300"} />
        <ArbStat label="Compounding Size" value={money(arbitrage?.startAmount ?? 0)} />
        <ArbStat label="Pairs Scanned" value={String(arbitrage?.pairCount ?? 0)} />
      </div>

      <div className="mt-4 overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="text-zinc-500">
            <tr>
              <th className="py-2">Leg</th>
              <th>Side</th>
              <th>Pair</th>
              <th>Price</th>
              <th>Volume</th>
            </tr>
          </thead>
          <tbody>
            {(best?.legs ?? []).map((leg, index) => (
              <tr key={`${leg.pair}-${index}`} className="border-t border-zinc-800">
                <td className="py-3 font-semibold">{index + 1}</td>
                <td><Badge tone={leg.side === "buy" ? "profit" : "caution"}>{String(leg.side)}</Badge></td>
                <td>{String(leg.pair)}</td>
                <td>{Number(leg.price).toLocaleString(undefined, { maximumFractionDigits: 8 })}</td>
                <td>{Number(leg.volume).toLocaleString(undefined, { maximumSignificantDigits: 8 })} {String(leg.volume_asset)}</td>
              </tr>
            ))}
            {!best && (
              <tr className="border-t border-zinc-800">
                <td colSpan={5} className="py-4 text-zinc-500">No route currently clears the configured net-profit threshold.</td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      <div className="mt-4 grid gap-2 text-xs text-zinc-500 sm:grid-cols-3">
        <div>Mode: {arbitrage?.executeLive ? "live IOC execution" : "dry-run scan"}</div>
        <div>Capital: {arbitrage?.compoundSizing ? `${arbitrage.capitalPct}% compounded` : "fixed size"}</div>
        <div>Cooldown: {arbitrage?.cooldownSeconds ?? 0}s</div>
      </div>
    </Card>
  );
}

function ArbStat({ label, value, tone = "text-zinc-100" }: { label: string; value: string; tone?: string }) {
  return (
    <div className="border-l border-zinc-800 pl-3">
      <div className="text-xs uppercase tracking-wide text-zinc-500">{label}</div>
      <div className={`mt-1 truncate text-lg font-black ${tone}`}>{value}</div>
    </div>
  );
}
