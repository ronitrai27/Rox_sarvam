/** Adds or changes one skill: its name, and what ROX should do. */
import { useState } from "react";
import { GlassButton } from "@/modules/brand/GlassButton";
import { Title } from "./Title";
import { LONGEST, LONGEST_NAME, type Skill } from "./types";

type Props = {
  skill: Skill;
  saving: boolean;
  problem?: string;
  onSave: (skill: Skill) => void;
  onCancel: () => void;
};

const field =
  "mt-1.5 block w-full rounded-2xl px-4 font-normal -outline-offset-2 ring-1 ring-black/10 ring-inset placeholder:text-quiet/80";

export function SkillForm(props: Props) {
  const { skill, saving, problem, onSave, onCancel } = props;
  const [name, setName] = useState(skill.name);
  const [instructions, setInstructions] = useState(skill.instructions);
  const ready = name.trim() && instructions.trim();

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        if (ready) onSave({ ...skill, name, instructions });
      }}
    >
      <Title name={skill.name ? "Change the skill" : "Add a skill"}>
        Say when to use it and what good work looks like.
      </Title>
      <label className="mt-5 block text-sm font-medium">
        Name
        <input
          value={name}
          maxLength={LONGEST_NAME}
          onChange={(event) => setName(event.target.value)}
          placeholder="Replies to my landlord"
          className={`${field} h-12 text-base`}
        />
      </label>
      <label className="mt-4 block text-sm font-medium">
        Instructions
        <textarea
          value={instructions}
          maxLength={LONGEST}
          onChange={(event) => setInstructions(event.target.value)}
          placeholder="Polite and firm. Mention the flat number. Three sentences at most, and always ask for a date."
          className={`${field} h-44 resize-none py-3 text-base`}
        />
      </label>
      {problem && (
        <p role="alert" className="mt-3 text-sm text-red-700">
          {problem}
        </p>
      )}
      <div className="mt-5 flex justify-end gap-2">
        <button
          type="button"
          onClick={onCancel}
          className="h-11 cursor-pointer rounded-full px-5 font-medium transition-colors hover:bg-black/5"
        >
          Cancel
        </button>
        <GlassButton type="submit" disabled={saving || !ready}>
          {saving ? "Saving" : "Save skill"}
        </GlassButton>
      </div>
    </form>
  );
}
