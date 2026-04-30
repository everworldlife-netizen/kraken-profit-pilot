"use client";
import { AppShell } from "@/components/app-shell";
import { SignalCard } from "@/components/signal-card";
import { Card } from "@/components/ui/card";
import { useAppStore } from "@/lib/store";

export default function SignalsPage() {
  const signals = useAppStore((s) => s.snapshot.signals ?? []);
  return <AppShell><section className="space-y-5 p-5"><Card><h1 className="text-2xl font-black">Social Signals</h1><p className="mt-2 text-zinc-400">X-style signals can confirm, reduce, or block technical trades. They never trigger buys by themselves.</p></Card><div className="grid gap-4 md:grid-cols-3">{signals.map((signal) => <SignalCard key={signal.pair} signal={signal} />)}</div></section></AppShell>;
}
