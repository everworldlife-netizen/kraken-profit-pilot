import { Progress } from "./ui/progress";

export function ProfitProgressBar({ start = 1000, current = 1000, targetPct = 1 }: { start?: number; current?: number; targetPct?: number }) {
  const progress = ((current - start) / (start * targetPct / 100)) * 100;
  return <div><div className="mb-2 flex justify-between text-sm text-zinc-400"><span>Session target</span><span>{Math.max(0, progress).toFixed(0)}%</span></div><Progress value={progress} /></div>;
}
