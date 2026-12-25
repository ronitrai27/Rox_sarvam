/** The user's jobs, live. On a laptop the panel opens by itself when a job starts or needs an answer. */
import { useCallback, useEffect, useState } from "react";
import { gateway, Problem } from "@/lib/gateway";
import { followEvents } from "./followEvents";
import { learn } from "./learn";
import type { GatewayEvent, Job } from "./types";

const OPENS_THE_PANEL = ["queued", "asking"];

const laptop = () => window.matchMedia("(min-width: 64rem)");

export function useActivity(signedIn: boolean) {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [ready, setReady] = useState(false);
  const [online, setOnline] = useState(true);
  const [workerAwake, setWorkerAwake] = useState(true);
  const [open, setOpen] = useState(false);
  const [problem, setProblem] = useState("");

  useEffect(() => {
    if (!signedIn) return;
    const stop = new AbortController();
    let live = false;
    let past: GatewayEvent[] = [];
    setJobs([]);

    followEvents(
      stop.signal,
      (name, data) => {
        if (name === "worker") setWorkerAwake(data.awake);
        if (name === "step" && !live) past.push(data);
        if (name === "step" && live) {
          setJobs((before) => learn(before, data));
          if (laptop().matches && OPENS_THE_PANEL.includes(data.kind))
            setOpen(true);
        }
        if (name === "ready" && !live) {
          live = true;
          const story = past.reduce(learn, []);
          past = [];
          setJobs(story);
          setReady(true);
          if (laptop().matches && story.some((job) => job.state === "waiting"))
            setOpen(true);
        }
      },
      setOnline,
    );
    return () => stop.abort();
  }, [signedIn]);

  useEffect(() => {
    const screen = laptop();
    const closeWhenSmall = () => !screen.matches && setOpen(false);
    screen.addEventListener("change", closeWhenSmall);
    return () => screen.removeEventListener("change", closeWhenSmall);
  }, []);

  const send = useCallback(async (job: Job, what: string, body: object) => {
    setProblem("");
    try {
      const path = `/v1/jobs/${job.id}/${what}`;
      const problems = {
        409: "This was already answered.",
        410: "This job is already over.",
      };
      await gateway("POST", path, { body, problems });
      return true;
    } catch (error) {
      setProblem(
        error instanceof Problem ? error.message : "That did not work.",
      );
      return false;
    }
  }, []);

  return { jobs, ready, online, workerAwake, open, setOpen, problem, send };
}

export type Activity = ReturnType<typeof useActivity>;
