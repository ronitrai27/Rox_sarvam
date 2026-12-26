/** One line of the audit log as the gateway sends it, and what the user can filter by. */
export type Line = {
  id: string;
  at: number;
  who: "You" | "ROX";
  action: string;
  what: string;
  task: string | null;
  app: string | null;
  data: Record<string, unknown>;
};

export type Filter = {
  who: string;
  action: string;
  app: string;
  search: string;
};

export const NO_FILTER: Filter = { who: "", action: "", app: "", search: "" };

export const COLORS: Record<string, string> = {
  Task: "bg-blue-50 text-blue-700 ring-blue-200",
  Thinking: "bg-violet-50 text-violet-700 ring-violet-200",
  Tool: "bg-green-50 text-green-700 ring-green-200",
  Approval: "bg-orange-50 text-orange-700 ring-orange-200",
  Check: "bg-teal-50 text-teal-700 ring-teal-200",
  Problem: "bg-red-50 text-red-700 ring-red-200",
  Call: "bg-pink-50 text-pink-700 ring-pink-200",
  Connection: "bg-cyan-50 text-cyan-800 ring-cyan-200",
  Memory: "bg-amber-50 text-amber-800 ring-amber-200",
  Settings: "bg-stone-50 text-stone-700 ring-stone-200",
  "Sign in": "bg-stone-50 text-stone-700 ring-stone-200",
  Export: "bg-stone-50 text-stone-700 ring-stone-200",
};
