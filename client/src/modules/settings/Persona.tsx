/** Who ROX should be and how it should work, in the user's own words. */
import { useState } from "react";
import { GlassButton } from "@/modules/brand/GlassButton";
import { Title } from "./Title";
import { LONGEST } from "./types";
import type { Saved } from "./useSettings";
import { Waiting } from "./Waiting";

export function Persona(saved: Saved) {
  const { settings, saving, problem, save } = saved;
  const [draft, setDraft] = useState<string>();
  const text = draft ?? settings?.persona ?? "";
  const changed = text.trim() !== settings?.persona;

  return (
    <>
      <Title name="Persona">
        Tell ROX who to be and how to work for you. It follows this in every
        call and every task.
      </Title>
      {!settings ? (
        <Waiting {...saved} />
      ) : (
        <form
          onSubmit={async (event) => {
            event.preventDefault();
            if (await save({ persona: text })) setDraft(undefined);
          }}
        >
          <textarea
            aria-label="Persona"
            value={text}
            maxLength={LONGEST}
            onChange={(event) => setDraft(event.target.value)}
            placeholder="Be a calm coach. Call me Asha. Keep my emails short and friendly, and never book anything before 10 in the morning."
            className="mt-5 block h-56 w-full resize-none rounded-2xl p-4 -outline-offset-2 ring-1 ring-black/10 ring-inset placeholder:text-quiet/80"
          />
          <div className="mt-4 flex items-center justify-between gap-4">
            <p className="text-sm text-quiet tabular-nums">
              {text.length} / {LONGEST}
            </p>
            <GlassButton type="submit" disabled={saving || !changed}>
              {saving ? "Saving" : changed ? "Save" : "Saved"}
            </GlassButton>
          </div>
          {problem && (
            <p role="alert" className="mt-3 text-sm text-red-700">
              {problem}
            </p>
          )}
          <p className="mt-4 text-sm text-pretty text-quiet">
            A call that is already running keeps the old one. ROX always asks
            before it sends anything, whatever you write here.
          </p>
        </form>
      )}
    </>
  );
}
