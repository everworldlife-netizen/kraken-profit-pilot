"use client";
import { AppShell } from "@/components/app-shell";
import { LearningCard } from "@/components/learning-card";
import { Card } from "@/components/ui/card";
import { useAppStore } from "@/lib/store";

export default function LearningPage() {
  const learning = useAppStore((s) => s.snapshot.learning);
  return <AppShell><section className="space-y-5 p-5"><Card><h1 className="text-2xl font-black">Learning</h1><p className="mt-2 text-zinc-400">Practice strategies compare alternate settings against the approved strategy. Auto-promotion is disabled by default and can never enable live trading.</p></Card><div className="grid gap-4 md:grid-cols-2">{(learning?.strategies ?? []).map((st) => <LearningCard key={String(st.version)} strategy={st} />)}</div></section></AppShell>;
}
