/** Loads the settings and saves them. `save` tells whether it worked, so a form can stay open when it did not. */
import { useCallback, useEffect, useState } from "react";
import { gateway, Problem } from "@/lib/gateway";
import type { Settings } from "./types";

export function useSettings() {
  const [settings, setSettings] = useState<Settings>();
  const [saving, setSaving] = useState(false);
  const [problem, setProblem] = useState<string>();

  const attempt = useCallback(async (work: () => Promise<Response>) => {
    setProblem(undefined);
    try {
      const { persona, skills }: Settings = await (await work()).json();
      setSettings({ persona, skills });
      return true;
    } catch (error) {
      setProblem(
        error instanceof Problem ? error.message : "Something went wrong.",
      );
      return false;
    }
  }, []);

  const load = useCallback(
    () => attempt(() => gateway("GET", "/v1/settings", {})),
    [attempt],
  );

  useEffect(() => {
    load();
  }, [load]);

  async function save(news: Partial<Settings>) {
    if (!settings) return false;
    setSaving(true);
    const body = { ...settings, ...news };
    const saved = await attempt(() => gateway("PUT", "/v1/settings", { body }));
    setSaving(false);
    return saved;
  }

  return { settings, saving, problem, load, save };
}

export type Saved = ReturnType<typeof useSettings>;
