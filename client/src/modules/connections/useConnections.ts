/** The user's connected apps. Connect opens the app's own login page, which comes back to /home. */
import { useCallback, useEffect, useState } from "react";
import { gateway, Problem } from "@/lib/gateway";

const problems = { 502: "Your apps can't be reached right now. Try again." };

export function useConnections() {
  const [connected, setConnected] = useState<string[]>();
  const [busy, setBusy] = useState<string>();
  const [problem, setProblem] = useState<string>();

  const attempt = useCallback(async (work: () => Promise<void>) => {
    setProblem(undefined);
    try {
      await work();
    } catch (error) {
      setBusy(undefined);
      setProblem(
        error instanceof Problem ? error.message : "Something went wrong.",
      );
    }
  }, []);

  const load = useCallback(
    () =>
      attempt(async () => {
        const answer = await gateway("GET", "/v1/connections", { problems });
        setConnected(await answer.json());
      }),
    [attempt],
  );

  useEffect(() => {
    load();
  }, [load]);

  const connect = (slug: string) =>
    attempt(async () => {
      setBusy(slug);
      const path = `/v1/connections/${slug}`;
      const answer = await gateway("POST", path, { problems });
      window.location.assign((await answer.json()).url);
    });

  const disconnect = (slug: string) =>
    attempt(async () => {
      setBusy(slug);
      await gateway("DELETE", `/v1/connections/${slug}`, { problems });
      setConnected((apps) => apps?.filter((app) => app !== slug));
      setBusy(undefined);
    });

  return { connected, busy, problem, load, connect, disconnect };
}
