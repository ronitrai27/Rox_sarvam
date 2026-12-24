/** What the voice server tells the page, and what the page shows. */
export type Step = {
  tool: string;
  doing: string;
  done: boolean;
  refused?: boolean;
};

export type Approval = {
  id: string;
  action: string;
  details: Record<string, string | string[]>;
};

export type Task = {
  id: string;
  title: string;
  state: "running" | "waiting" | "done" | "failed" | "cancelled";
  steps: Step[];
  result: string;
  approval: Approval | null;
};

export type VoiceEvent =
  | { type: "speech" | "resume" | "thinking" | "speaking" | "quiet" | "noise" }
  | { type: "text"; text: string; final: boolean }
  | { type: "turn" | "agent"; text: string }
  | { type: "error"; message: string }
  | ({ type: "job" } & Task);

export type CallView = {
  status: "off" | "connecting" | "on";
  muted: boolean;
  before: string;
  said: { who: "you" | "rox"; text: string; final: boolean };
  hint: string;
  problem: string;
  tasks: Task[];
};
