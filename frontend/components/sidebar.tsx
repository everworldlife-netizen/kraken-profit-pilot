import Link from "next/link";
import { Activity, BarChart3, Bot, Brain, History, Radar, Settings, Shield, Terminal } from "lucide-react";

const items = [
  ["Command Center", "/dashboard", Terminal],
  ["Trading", "/trading", Activity],
  ["Agents", "/agents", Bot],
  ["Signals", "/signals", Radar],
  ["Learning", "/learning", Brain],
  ["History", "/history", History],
  ["Safety", "/safety", Shield],
  ["Settings", "/settings", Settings]
] as const;

export function Sidebar() {
  return <aside className="hidden min-h-screen w-64 shrink-0 border-r border-zinc-800 bg-black/75 p-4 lg:block"><div className="mb-8 text-xl font-black tracking-tight">Kraken Profit Pilot</div><nav className="space-y-1">{items.map(([label, href, Icon]) => <Link key={href} href={href} className="flex items-center gap-3 rounded-xl px-3 py-2 text-sm text-zinc-300 hover:bg-zinc-900 hover:text-white"><Icon size={17} />{label}</Link>)}</nav><p className="mt-8 text-xs leading-5 text-zinc-500">Profit is the goal. Profit is never guaranteed. Capital protection comes first.</p></aside>;
}
