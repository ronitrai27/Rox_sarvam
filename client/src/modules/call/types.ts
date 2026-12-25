/** What the voice server tells the page, and what the page shows. */
export type VoiceEvent =
  | { type: "speech" | "resume" | "thinking" | "speaking" | "quiet" | "noise" }
  | { type: "text"; text: string; final: boolean }
  | { type: "turn" | "agent"; text: string }
  | { type: "error"; message: string };

export type CallView = {
  status: "off" | "connecting" | "on";
  muted: boolean;
  before: string;
  said: { who: "you" | "rox"; text: string; final: boolean };
  hint: string;
  problem: string;
};
