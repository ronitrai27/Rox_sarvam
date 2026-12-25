/** One line of a job's story as the gateway sends it, and the job as the panel shows it. */
export type GatewayEvent = {
  id: number;
  job: string;
  kind: string;
  // biome-ignore lint/suspicious/noExplicitAny: every kind of event carries its own fields
  data: any;
  at: number;
};

export type Details = Record<string, unknown>;

export type Step = {
  key: string;
  kind: "thinking" | "plan" | "tool" | "check" | "note";
  state: "now" | "asking" | "done" | "failed" | "refused";
  title: string;
  began: number;
  ms?: number;
  app?: string;
  args?: Details;
  lines?: string[];
  text?: string;
  tokens?: number;
};

export type Job = {
  id: string;
  title: string;
  task: string;
  state: "queued" | "running" | "waiting" | "done" | "failed" | "stopped";
  began: number;
  ended?: number;
  tokens: number;
  tokenLimit: number;
  steps: Step[];
  result: string;
  liked: boolean | null;
};
