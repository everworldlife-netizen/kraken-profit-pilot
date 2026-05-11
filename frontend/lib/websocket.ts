"use client";
import { getSnapshot } from "./api";
import { useAppStore } from "./store";

const WS_BASE = process.env.NEXT_PUBLIC_WS_BASE ?? "ws://localhost:8000";
const API_TOKEN = process.env.NEXT_PUBLIC_API_SECRET_KEY ?? "";

function wsUrl() {
  const base = WS_BASE + "/ws";
  return API_TOKEN ? `${base}?token=${encodeURIComponent(API_TOKEN)}` : base;
}

export function connectSnapshotStream() {
  const setSnapshot = useAppStore.getState().setSnapshot;
  const setConnected = useAppStore.getState().setConnected;
  let socket: WebSocket | null = new WebSocket(wsUrl());
  socket.onopen = () => setConnected(true);
  socket.onmessage = (event) => setSnapshot(JSON.parse(event.data));
  socket.onclose = () => {
    setConnected(false);
    getSnapshot().then(setSnapshot).catch(() => undefined);
    setTimeout(connectSnapshotStream, 2500);
  };
  socket.onerror = () => {
    setConnected(false);
    socket?.close();
  };
  return () => socket?.close();
}
