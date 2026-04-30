"use client";
import { useEffect, useRef } from "react";
import { createChart, ColorType } from "lightweight-charts";
import type { Ticker } from "@/lib/types";
import { Card } from "./ui/card";

export function TradingChart({ tickers }: { tickers?: Ticker[] }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!ref.current) return;
    const chart = createChart(ref.current, { height: 360, layout: { background: { type: ColorType.Solid, color: "transparent" }, textColor: "#a1a1aa" }, grid: { vertLines: { color: "#27272a" }, horzLines: { color: "#27272a" } } });
    const series = chart.addCandlestickSeries({ upColor: "#35f59d", downColor: "#ff4d5e", borderVisible: false, wickUpColor: "#35f59d", wickDownColor: "#ff4d5e" });
    const base = tickers?.[0]?.last ?? 65000;
    const now = Math.floor(Date.now() / 1000);
    series.setData(Array.from({ length: 60 }, (_, i) => { const close = base * (1 + Math.sin(i / 8) * 0.006 + (Math.random() - .5) * .004); return { time: (now - (60 - i) * 60) as never, open: close * .998, high: close * 1.004, low: close * .996, close }; }));
    chart.timeScale().fitContent();
    return () => chart.remove();
  }, [tickers]);
  return <Card className="p-4"><div className="mb-3 flex items-center justify-between"><h2 className="font-bold">Live Trading Chart</h2><span className="text-xs text-zinc-500">buy-low zones / targets / safety exits</span></div><div ref={ref} className="h-[360px]" /></Card>;
}
