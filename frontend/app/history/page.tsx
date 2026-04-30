"use client";
import { AppShell } from "@/components/app-shell";
import { Card } from "@/components/ui/card";
import { useAppStore } from "@/lib/store";

export default function HistoryPage() {
  const trades = useAppStore((s) => s.snapshot.trades ?? []);
  return <AppShell><section className="p-5"><Card><div className="mb-4 flex justify-between"><h1 className="text-2xl font-black">Trade Journal</h1><a className="text-profit" href="http://localhost:8000/api/journal/export.csv">CSV export</a></div><div className="overflow-x-auto"><table className="w-full text-left text-sm"><thead className="text-zinc-500"><tr><th>Pair</th><th>Action</th><th>Price</th><th>Quantity</th><th>P/L</th><th>Reason</th></tr></thead><tbody>{trades.map((t, i) => <tr key={i} className="border-t border-zinc-800"><td className="py-3">{String(t.pair)}</td><td>{String(t.side)}</td><td>{String(t.price)}</td><td>{String(t.volume)}</td><td>{String(t.pnl ?? 0)}</td><td className="text-zinc-400">{String(t.reason ?? "")}</td></tr>)}</tbody></table></div></Card></section></AppShell>;
}
