"use client";
import { getSnapshot } from "./api";
import { useAppStore } from "./store";

export function connectSnapshotStream() {
  const setSnapshot = useAppStore.getState().setSnapshot;
  const setConnected = useAppStore.getState().setConnected;
  const url = (process.env.NEXT_PUBLIC_WS_BASE ?? "ws://localhost:8000") + "/ws";
  let socket: WebSocket | null = new WebSocket(url);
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
