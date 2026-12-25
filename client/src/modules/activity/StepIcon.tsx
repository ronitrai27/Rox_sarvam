/** The square beside a step: the app's logo, a sign for the rest, and ROX itself on the step that is running. */
import {
  Globe,
  Lightbulb,
  ListChecks,
  Monitor,
  Pencil,
  RotateCcw,
  ShieldCheck,
  Wrench,
} from "lucide-react";
import Image from "next/image";
import { Creature, Eyes } from "@/modules/brand/Creature";
import { APPS } from "@/modules/connections/apps";
import type { Step } from "./types";

export function StepIcon({ step }: { step: Step }) {
  return (
    <span className="relative z-10 grid size-8 shrink-0 place-items-center rounded-[0.6rem] bg-white shadow-sm ring-1 ring-black/10">
      <Sign step={step} />
    </span>
  );
}

function Sign({ step }: { step: Step }) {
  const logo = step.app && APPS.find((app) => app.slug === step.app)?.logo;

  if (step.state === "now") {
    return (
      <svg
        viewBox="-56 -56 112 112"
        className="loader size-6"
        role="img"
        aria-label="Working"
      >
        <Creature />
        <Eyes />
      </svg>
    );
  }
  if (logo) {
    return (
      <Image
        src={logo}
        alt=""
        width={18}
        height={18}
        className="size-4.5 object-contain"
      />
    );
  }
  const Icon = {
    thinking: Lightbulb,
    plan: ListChecks,
    tool: { web: Globe, computer: Monitor }[step.app ?? ""] ?? Wrench,
    check: step.state === "failed" ? RotateCcw : ShieldCheck,
    note: step.state === "failed" ? RotateCcw : Pencil,
  }[step.kind];
  return <Icon className="size-4 text-quiet" strokeWidth={1.75} aria-hidden />;
}
