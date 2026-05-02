"use client";
import { useEffect } from "react";
import { connectSnapshotStream } from "@/lib/websocket";
import { useAppStore } from "@/lib/store";
import { ModeBadge } from "./mode-badge";
import { EmergencyStopButton } from "./emergency-stop-button";

export function Topbar() {
  const snapshot = useAppStore((s) => s.snapshot);
  const connected = useAppStore((s) => s.connected);
  useEffect(() => connectSnapshotStream(), []);
  return <header className="sticky top-0 z-20 flex flex-wrap items-center justify-between gap-3 border-b border-zinc-800 bg-black/80 px-5 py-3 backdrop-blur"><div className="flex items-center gap-3"><ModeBadge mode={snapshot.mode} /><span className="rounded-full border border-zinc-700 px-3 py-1 text-xs uppercase tracking-wide text-zinc-300">{snapshot.strategyMode ?? "hybrid"}</span><span className="text-sm text-zinc-400">Kraken: {snapshot.krakenStatus ?? "starting"}</span><span className={connected ? "text-profit text-sm" : "text-caution text-sm"}>{connected ? "Live stream connected" : "Reconnecting"}</span></div><EmergencyStopButton /></header>;
}
