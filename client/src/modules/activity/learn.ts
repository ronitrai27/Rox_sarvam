/** Turns the gateway's events into jobs with steps. The same events always give the same picture, so a refresh loses nothing. */
import type { GatewayEvent, Job, Step } from "./types";

const MODELS: Record<string, string> = {
  "gpt-6-luna": "GPT-6 Luna",
  "sarvam-105b-conversations": "Sarvam 105B",
};

export const isActive = (job: Job) =>
  ["queued", "running", "waiting"].includes(job.state);

export function learn(jobs: Job[], event: GatewayEvent): Job[] {
  if (event.kind === "queued") return [...jobs, newJob(event)];
  return jobs.map((job) => (job.id === event.job ? next(job, event) : job));
}

function newJob({ job, data, at }: GatewayEvent): Job {
  return {
    id: job,
    title: data.title,
    task: data.task,
    state: "queued",
    began: at,
    tokens: 0,
    tokenLimit: data.token_limit,
    steps: [],
    result: "",
    liked: null,
  };
}

function next(job: Job, event: GatewayEvent): Job {
  const { kind, data, at, id } = event;
  const add = (step: Partial<Step> & Pick<Step, "kind" | "title">): Job => ({
    ...job,
    steps: [...job.steps, { key: `${id}`, state: "done", began: at, ...step }],
  });
  const change = (key: string | undefined, news: Partial<Step>): Job => ({
    ...job,
    steps: job.steps.map((step) =>
      step.key === key ? { ...step, ...news } : step,
    ),
  });

  switch (kind) {
    case "started":
      return { ...job, state: "running" };
    case "thinking":
      return {
        ...add({ kind: "thinking", state: "now", title: "Thinking" }),
        state: "running",
      };
    case "thought": {
      const open = job.steps.findLast(
        (step) => step.kind === "thinking" && step.state === "now",
      );
      const tokens = data.tokens_in + data.tokens_out;
      return {
        ...change(open?.key, {
          state: "done",
          title: "Thought",
          ms: at - (open?.began ?? at),
          tokens,
          text: data.text,
          lines: [
            `Model: ${MODELS[data.model] ?? data.model}, answered in ${(data.ms / 1000).toFixed(1)} s`,
            `Tokens: ${data.tokens_in.toLocaleString("en-IN")} read, ${data.tokens_out.toLocaleString("en-IN")} written`,
            ...(data.switched ? [data.switched] : []),
          ],
        }),
        tokens: job.tokens + tokens,
      };
    }
    case "plan":
      return add({
        kind: "plan",
        title: `Planned ${data.steps.length} ${data.steps.length === 1 ? "step" : "steps"}`,
        lines: data.steps,
      });
    case "asking":
      return {
        ...add({
          key: data.call,
          kind: "tool",
          state: "asking",
          title: data.doing,
          app: data.app,
          args: data.args,
        }),
        state: "waiting",
      };
    case "answered": {
      const answered = change(data.call, {
        state: data.yes ? "now" : "refused",
        text: data.change ? `You asked for a change: ${data.change}` : "",
      });
      const asking = answered.steps.some((step) => step.state === "asking");
      return { ...answered, state: asking ? "waiting" : "running" };
    }
    case "tool_started": {
      const known = job.steps.some((step) => step.key === data.call);
      if (known) return change(data.call, { state: "now", began: at });
      return add({
        key: data.call,
        kind: "tool",
        state: "now",
        title: data.doing,
        app: data.app,
        args: data.args,
      });
    }
    case "tool_done":
    case "tool_failed":
      return change(data.call, {
        state: kind === "tool_done" ? "done" : "failed",
        ms: data.ms,
        text: data.result,
      });
    case "retrying":
      return add({
        kind: "note",
        state: "failed",
        title: "Trying this step again",
        text: data.reason,
      });
    case "checked":
      return add({
        kind: "check",
        state: data.good ? "done" : "failed",
        title: data.good ? "Checked the answer" : "Checked, looking again",
        lines: data.unread
          ? ["It had not read the whole page yet"]
          : [
              `Answers the whole question: ${Math.round(data.complete * 100)}% likely`,
              `Facts are in the pages it read: ${Math.round(data.backed * 100)}% likely`,
              "Checked by Sarvam Prism",
            ],
      });
    case "compacted":
      return {
        ...add({
          kind: "note",
          title: "Shortened its notes to save tokens",
          text: data.text,
          lines: [
            `From about ${data.before.toLocaleString("en-IN")} to ${data.after.toLocaleString("en-IN")} tokens`,
            `Written by ${MODELS[data.model] ?? data.model}`,
          ],
        }),
        tokens: job.tokens + data.tokens_in + data.tokens_out,
      };
    case "changed":
      return add({
        kind: "note",
        title: "You changed the task",
        text: data.text,
      });
    case "rated":
      return { ...job, liked: data.liked };
    case "done":
    case "failed":
    case "stopped":
      return {
        ...job,
        state: kind,
        ended: at,
        result: data.result ?? data.error ?? "",
        steps: job.steps.map((step) =>
          step.state === "now" || step.state === "asking"
            ? { ...step, state: kind === "failed" ? "failed" : "refused" }
            : step,
        ),
      };
    default:
      return job;
  }
}
