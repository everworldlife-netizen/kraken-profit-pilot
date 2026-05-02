import type { Opportunity } from "@/lib/types";
import { Card } from "./ui/card";
import { Badge } from "./ui/badge";

export function OpportunityTable({ rows = [] }: { rows?: Opportunity[] }) {
  const visibleRows = rows.slice(0, 20);
  return <Card><div className="mb-4 flex items-center justify-between gap-3"><h2 className="font-bold">Opportunity Ranking</h2><span className="text-xs uppercase tracking-wide text-zinc-500">Top {visibleRows.length} of {rows.length}</span></div><div className="overflow-x-auto"><table className="w-full text-left text-sm"><thead className="text-zinc-500"><tr><th className="py-2">Pair</th><th>Action</th><th>Profit Score</th><th>Size</th><th>Reason</th></tr></thead><tbody>{visibleRows.map((row) => <tr key={row.pair} className="border-t border-zinc-800"><td className="py-3 font-semibold">{row.pair}</td><td><Badge tone={row.action === "buy" ? "profit" : row.action === "protect" ? "danger" : "neutral"}>{row.action}</Badge></td><td>{row.score.toFixed(0)}</td><td>{row.size_multiplier}x</td><td className="max-w-xl text-zinc-400">{row.explanation}</td></tr>)}</tbody></table></div></Card>;
}
