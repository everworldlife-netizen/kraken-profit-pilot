"use client";
import { useEffect, useRef, useState } from "react";
import { Bot, Send, Loader2 } from "lucide-react";
import { streamAIChat } from "@/lib/api";
import type { AIChatMessage } from "@/lib/types";

function MessageBubble({ msg }: { msg: AIChatMessage & { streaming?: boolean } }) {
  const isUser = msg.role === "user";
  return (
    <div className={`flex ${isUser ? "justify-end" : "justify-start"}`}>
      <div
        className={`max-w-[85%] rounded-2xl px-4 py-2.5 text-sm leading-relaxed ${
          isUser
            ? "bg-blue-600 text-white"
            : "border border-zinc-700 bg-zinc-900 text-zinc-100"
        }`}
      >
        {msg.content}
        {msg.streaming && (
          <span className="ml-1 inline-block h-3 w-1 animate-pulse bg-current opacity-70" />
        )}
      </div>
    </div>
  );
}

export function AiAnalystPanel() {
  const [messages, setMessages] = useState<(AIChatMessage & { streaming?: boolean })[]>([
    {
      role: "assistant",
      content:
        "Hello! I'm your AI market analyst. Ask me anything about current market conditions, the bot's recent decisions, arbitrage opportunities, or risk state. I have live access to the trading engine data.",
    },
  ]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [toolActivity, setToolActivity] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, toolActivity]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    const text = input.trim();
    if (!text || loading) return;
    setInput("");
    setLoading(true);
    setToolActivity(null);

    const userMsg: AIChatMessage = { role: "user", content: text };
    const historyForApi = [
      ...messages.filter((m) => !m.streaming).map((m) => ({ role: m.role, content: m.content })),
      userMsg,
    ] as AIChatMessage[];

    setMessages((prev) => [...prev, userMsg, { role: "assistant", content: "", streaming: true }]);

    try {
      let accumulated = "";
      for await (const event of streamAIChat(historyForApi)) {
        if (event.type === "text" && event.text) {
          accumulated += event.text;
          setMessages((prev) => {
            const updated = [...prev];
            updated[updated.length - 1] = { role: "assistant", content: accumulated, streaming: true };
            return updated;
          });
          setToolActivity(null);
        } else if (event.type === "tool_call" && event.tool) {
          setToolActivity(`Checking ${event.tool.replace(/_/g, " ")}…`);
        } else if (event.type === "done") {
          setMessages((prev) => {
            const updated = [...prev];
            updated[updated.length - 1] = { role: "assistant", content: accumulated };
            return updated;
          });
        } else if (event.type === "error" && event.text) {
          setMessages((prev) => {
            const updated = [...prev];
            updated[updated.length - 1] = { role: "assistant", content: `Error: ${event.text}` };
            return updated;
          });
        }
      }
    } catch (err) {
      setMessages((prev) => {
        const updated = [...prev];
        updated[updated.length - 1] = {
          role: "assistant",
          content: "Sorry, I couldn't reach the AI backend. Check that ANTHROPIC_API_KEY is set.",
        };
        return updated;
      });
    } finally {
      setLoading(false);
      setToolActivity(null);
    }
  }

  return (
    <div className="flex h-full min-h-[420px] flex-col rounded-2xl border border-zinc-800 bg-black/60">
      <div className="flex items-center gap-2 border-b border-zinc-800 px-4 py-3">
        <Bot size={17} className="text-blue-400" />
        <span className="text-sm font-semibold text-zinc-100">AI Analyst</span>
        <span className="ml-auto rounded-full bg-blue-900/50 px-2 py-0.5 text-xs text-blue-300">Claude</span>
      </div>

      <div className="flex-1 space-y-3 overflow-y-auto p-4">
        {messages.map((msg, i) => (
          <MessageBubble key={i} msg={msg} />
        ))}
        {toolActivity && (
          <div className="flex items-center gap-2 text-xs text-zinc-500">
            <Loader2 size={12} className="animate-spin" />
            {toolActivity}
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      <form onSubmit={handleSubmit} className="flex gap-2 border-t border-zinc-800 p-3">
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask about market conditions, signals, arbitrage…"
          disabled={loading}
          className="min-w-0 flex-1 rounded-xl border border-zinc-700 bg-zinc-900 px-3 py-2 text-sm text-zinc-100 placeholder-zinc-500 outline-none focus:border-blue-500 disabled:opacity-50"
        />
        <button
          type="submit"
          disabled={loading || !input.trim()}
          className="flex items-center gap-1.5 rounded-xl bg-blue-600 px-3 py-2 text-sm font-medium text-white hover:bg-blue-500 disabled:opacity-40"
        >
          {loading ? <Loader2 size={15} className="animate-spin" /> : <Send size={15} />}
        </button>
      </form>
    </div>
  );
}
