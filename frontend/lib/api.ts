import type { AIChatMessage, AIInsight, Snapshot } from "./types";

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

export async function getAIInsights(): Promise<AIInsight> {
  const res = await fetch(`${API_BASE}/api/ai/insights`, { cache: "no-store" });
  if (!res.ok) throw new Error("AI insights unavailable");
  return res.json();
}

export async function* streamAIChat(messages: AIChatMessage[]): AsyncGenerator<{ type: string; text?: string; tool?: string }> {
  const res = await fetch(`${API_BASE}/api/ai/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ messages }),
  });
  if (!res.ok || !res.body) throw new Error("AI chat unavailable");
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split("\n\n");
    buffer = lines.pop() ?? "";
    for (const line of lines) {
      if (line.startsWith("data: ")) {
        try {
          yield JSON.parse(line.slice(6));
        } catch {
          // skip malformed chunks
        }
      }
    }
  }
}
