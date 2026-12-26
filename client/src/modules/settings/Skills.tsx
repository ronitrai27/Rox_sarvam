/** The skills of ROX: how the user wants a certain kind of work done. Each can be switched off, changed or removed. */
import { Pencil, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { SkillForm } from "./SkillForm";
import { Title } from "./Title";
import { MOST_SKILLS, type Skill } from "./types";
import type { Saved } from "./useSettings";
import { Waiting } from "./Waiting";

const NEW: Skill = { name: "", instructions: "", on: true };
const iconButton =
  "grid size-11 cursor-pointer place-items-center rounded-full text-quiet transition-colors hover:bg-black/5 hover:text-foreground disabled:opacity-50";

export function Skills(saved: Saved) {
  const { settings, saving, problem, save } = saved;
  const [editing, setEditing] = useState<number>();
  const skills = settings?.skills ?? [];

  const put = (place: number, skill: Skill) =>
    save({
      skills:
        place === skills.length
          ? [...skills, skill]
          : skills.map((old, index) => (index === place ? skill : old)),
    });
  const remove = (place: number) =>
    save({ skills: skills.filter((_, index) => index !== place) });

  if (settings && editing !== undefined) {
    return (
      <SkillForm
        skill={skills[editing] ?? NEW}
        saving={saving}
        problem={problem}
        onCancel={() => setEditing(undefined)}
        onSave={async (skill) => {
          if (await put(editing, skill)) setEditing(undefined);
        }}
      />
    );
  }

  return (
    <>
      <Title name="Skills">
        Teach ROX how you want a kind of work done. It uses a skill when it fits
        the task.
      </Title>
      {!settings ? (
        <Waiting {...saved} />
      ) : (
        <>
          <ul className="mt-5 grid grid-cols-1 gap-2">
            {skills.map((skill, place) => (
              <li
                // biome-ignore lint/suspicious/noArrayIndexKey: two skills may share a name, and a row keeps no state
                key={place}
                className="flex items-center gap-1 rounded-2xl py-2 pr-2 pl-4 ring-1 ring-black/10"
              >
                <div
                  className={`min-w-0 flex-1 ${skill.on ? "" : "opacity-50"}`}
                >
                  <p className="truncate font-medium">{skill.name}</p>
                  <p className="truncate text-sm text-quiet">
                    {skill.instructions}
                  </p>
                </div>
                <button
                  type="button"
                  role="switch"
                  aria-checked={skill.on}
                  aria-label={`Use ${skill.name}`}
                  disabled={saving}
                  onClick={() => put(place, { ...skill, on: !skill.on })}
                  className="grid h-11 w-13 shrink-0 cursor-pointer place-items-center rounded-full"
                >
                  <span
                    className={`h-6 w-10 rounded-full p-0.5 transition-colors ${skill.on ? "bg-coral" : "bg-black/20"}`}
                  >
                    <span
                      className={`block size-5 rounded-full bg-white shadow transition-transform motion-reduce:transition-none ${skill.on ? "translate-x-4" : ""}`}
                    />
                  </span>
                </button>
                <button
                  type="button"
                  aria-label={`Change ${skill.name}`}
                  onClick={() => setEditing(place)}
                  className={iconButton}
                >
                  <Pencil className="size-4.5" strokeWidth={1.75} aria-hidden />
                </button>
                <button
                  type="button"
                  aria-label={`Remove ${skill.name}`}
                  disabled={saving}
                  onClick={() => remove(place)}
                  className={iconButton}
                >
                  <Trash2 className="size-4.5" strokeWidth={1.75} aria-hidden />
                </button>
              </li>
            ))}
          </ul>
          {skills.length === 0 && (
            <p className="rounded-2xl bg-stone-50 px-5 py-8 text-center text-sm text-pretty text-quiet">
              No skills yet. A good first one is how you like your emails
              written.
            </p>
          )}
          {problem && (
            <p role="alert" className="mt-3 text-sm text-red-700">
              {problem}
            </p>
          )}
          {skills.length < MOST_SKILLS ? (
            <button
              type="button"
              onClick={() => setEditing(skills.length)}
              className="mt-4 flex h-11 cursor-pointer items-center gap-2 rounded-full bg-black/5 pr-5 pl-4 text-sm font-medium transition-colors hover:bg-black/10"
            >
              <Plus className="size-4.5" aria-hidden />
              Add a skill
            </button>
          ) : (
            <p className="mt-4 text-sm text-quiet">
              {MOST_SKILLS} skills is the most. Remove one to add another.
            </p>
          )}
        </>
      )}
    </>
  );
}
