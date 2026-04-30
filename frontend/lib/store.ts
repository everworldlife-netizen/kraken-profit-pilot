"use client";
import { create } from "zustand";
import type { Snapshot } from "./types";

type AppState = {
  snapshot: Snapshot;
  connected: boolean;
  setSnapshot: (snapshot: Snapshot) => void;
  setConnected: (connected: boolean) => void;
};

export const useAppStore = create<AppState>((set) => ({
  snapshot: {},
  connected: false,
  setSnapshot: (snapshot) => set({ snapshot }),
  setConnected: (connected) => set({ connected })
}));
