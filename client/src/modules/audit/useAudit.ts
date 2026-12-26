/** Loads the audit log page by page, starts again when the filter changes, and downloads it as a CSV file. */
import { useCallback, useEffect, useRef, useState } from "react";
import { gateway, Problem } from "@/lib/gateway";
import { type Filter, type Line, NO_FILTER } from "./types";

const TYPING_PAUSE_MS = 250;

export function useAudit() {
  const [filter, setFilter] = useState(NO_FILTER);
  const [lines, setLines] = useState<Line[]>();
  const [more, setMore] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string>();
  const newest = useRef<AbortController>(null);

  const load = useCallback(async (filter: Filter, before = "") => {
    newest.current?.abort();
    newest.current = new AbortController();
    const { signal } = newest.current;
    setBusy(true);
    setProblem(undefined);
    try {
      const query = new URLSearchParams({ ...filter, before });
      const answer = await gateway("GET", `/v1/audit?${query}`, { signal });
      const page: { lines: Line[]; more: boolean } = await answer.json();
      if (signal.aborted) return;
      setLines((old) => (before && old ? [...old, ...page.lines] : page.lines));
      setMore(page.more);
    } catch (error) {
      if (!signal.aborted) setProblem(explain(error));
    }
    if (!signal.aborted) setBusy(false);
  }, []);

  useEffect(() => {
    const wait = setTimeout(() => load(filter), TYPING_PAUSE_MS);
    return () => clearTimeout(wait);
  }, [filter, load]);

  async function download() {
    setProblem(undefined);
    try {
      const query = new URLSearchParams(filter);
      const answer = await gateway("GET", `/v1/audit.csv?${query}`, {});
      const link = document.createElement("a");
      link.href = URL.createObjectURL(await answer.blob());
      link.download = `rox-audit-log-${new Date().toISOString().slice(0, 10)}.csv`;
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    } catch (error) {
      setProblem(explain(error));
    }
  }

  return {
    filter,
    change: (news: Partial<Filter>) => setFilter({ ...filter, ...news }),
    clear: () => setFilter(NO_FILTER),
    lines,
    more,
    busy,
    problem,
    again: () => load(filter),
    older: () => load(filter, lines?.at(-1)?.id),
    download,
  };
}

function explain(error: unknown) {
  return error instanceof Problem ? error.message : "Something went wrong.";
}
