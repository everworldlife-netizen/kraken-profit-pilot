import { cn } from "@/components/ui/utils";

export function Badge({ className, tone = "neutral", ...props }: React.HTMLAttributes<HTMLSpanElement> & { tone?: "profit" | "danger" | "caution" | "neutral" }) {
  const tones = { profit: "border-profit/40 bg-profit/10 text-profit", danger: "border-danger/40 bg-danger/10 text-danger", caution: "border-caution/40 bg-caution/10 text-caution", neutral: "border-zinc-700 bg-zinc-900 text-zinc-300" };
  return <span className={cn("inline-flex rounded-full border px-2.5 py-1 text-xs font-semibold", tones[tone], className)} {...props} />;
}
