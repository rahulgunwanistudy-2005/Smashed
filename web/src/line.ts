import type { Call as VoiceCall, Device } from "@twilio/voice-sdk";
import { useSyncExternalStore } from "react";
import { getPass } from "./api";

export type LineState = "idle" | "calling" | "open" | "failed";

let state: { status: LineState; muted: boolean; problem: string } = {
  status: "idle",
  muted: false,
  problem: "",
};
let device: Device | null = null;
let current: VoiceCall | null = null;
const listeners = new Set<() => void>();

function set(change: Partial<typeof state>) {
  state = { ...state, ...change };
  listeners.forEach((tell) => tell());
}

/** Call Ruth from this page. Returns the case number to watch. */
export async function call(caseId: string): Promise<string> {
  hangUp();
  set({ status: "calling", muted: false, problem: "" });
  try {
    const { code, token } = await getPass();
    // Loaded only when someone calls, so the page itself stays small
    const { Device: VoiceDevice } = await import("@twilio/voice-sdk");
    device = new VoiceDevice(token, { closeProtection: "You're on a call with Ruth." });
    current = await device.connect({ params: { code, case: caseId } });
    current.on("accept", () => set({ status: "open" }));
    current.on("disconnect", () => {
      current = null;
      device?.destroy();
      device = null;
      set({ status: "idle" });
    });
    current.on("error", (error: { code?: number }) => set({ status: "failed", problem: explain(error) }));
    return code;
  } catch (error) {
    const problem = error instanceof Error ? error.message : "The call didn't go through.";
    set({ status: "failed", problem });
    throw new Error(problem);
  }
}

function explain(error: { code?: number }) {
  if (error.code === 31401 || error.code === 31402)
    return "Your browser blocked the microphone. Allow it, then call again.";
  return "The call dropped. Call again, or use the phone number.";
}

export function hangUp() {
  current?.disconnect();
}

export function mute(muted: boolean) {
  current?.mute(muted);
  set({ muted });
}

export function useLine() {
  return useSyncExternalStore(
    (tell) => {
      listeners.add(tell);
      return () => listeners.delete(tell);
    },
    () => state,
  );
}
