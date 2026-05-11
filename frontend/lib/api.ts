import type { Snapshot } from "./types";

export const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";

export async function getSnapshot(): Promise<Snapshot> {
  const res = await fetch(`${API_BASE}/api/snapshot`, { cache: "no-store" });
  if (!res.ok) throw new Error("Backend snapshot unavailable");
  return res.json();
}

export async function emergencyStop() {
  const res = await fetch(`${API_BASE}/api/emergency-stop`, { method: "POST" });
  if (!res.ok) throw new Error("Emergency stop failed");
  return res.json();
}

export async function getAgentStatus() {
  const res = await fetch(`${API_BASE}/api/agents/status`, { cache: "no-store" });
  if (!res.ok) throw new Error("Agent status unavailable");
  return res.json();
}

export async function getAgentHistory() {
  const res = await fetch(`${API_BASE}/api/agents/history`, { cache: "no-store" });
  if (!res.ok) throw new Error("Agent history unavailable");
  return res.json();
}

export async function startAgents(intervalSeconds = 120, paperMode = true) {
  const res = await fetch(`${API_BASE}/api/agents/start`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ research_interval_seconds: intervalSeconds, paper_mode: paperMode }),
  });
  return res.json();
}

export async function stopAgents() {
  const res = await fetch(`${API_BASE}/api/agents/stop`, { method: "POST" });
  return res.json();
}

