import { Card } from "./ui/card";

export function MetricCard({ label, value, detail, tone = "profit" }: { label: string; value: string; detail?: string; tone?: "profit" | "danger" | "caution" }) {
  const color = tone === "danger" ? "text-danger" : tone === "caution" ? "text-caution" : "text-profit";
  return <Card><div className="text-xs uppercase tracking-wide text-zinc-500">{label}</div><div className={`mt-2 text-3xl font-black ${color}`}>{value}</div>{detail && <div className="mt-2 text-sm text-zinc-400">{detail}</div>}</Card>;
}
