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
