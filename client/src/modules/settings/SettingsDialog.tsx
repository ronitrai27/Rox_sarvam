/** The settings: a large dialog with its sections on the left, or on top on a phone. */
import { Brain, Keyboard, Plug, Sparkles, UserRound } from "lucide-react";
import { useState } from "react";
import { Dialog } from "@/modules/brand/Dialog";
import { Memory } from "./Memory";
import { Persona } from "./Persona";
import { Shortcuts } from "./Shortcuts";
import { Skills } from "./Skills";
import { Tools } from "./Tools";
import { useSettings } from "./useSettings";

const SECTIONS = [
  { name: "Shortcuts", icon: Keyboard, Section: Shortcuts },
  { name: "Persona", icon: UserRound, Section: Persona },
  { name: "Skills", icon: Sparkles, Section: Skills },
  { name: "Memory", icon: Brain, Section: Memory },
  { name: "Tools", icon: Plug, Section: Tools },
];

export function SettingsDialog({ onClose }: { onClose: () => void }) {
  const [current, setCurrent] = useState(SECTIONS[0]);
  const saved = useSettings();

  return (
    <Dialog
      titleId="settings-title"
      onClose={onClose}
      className="h-[min(42rem,calc(100dvh-2rem))] w-[min(60rem,calc(100vw-2rem))] max-w-none"
    >
      <div className="flex h-full flex-col md:flex-row">
        <div className="shrink-0 bg-stone-50 px-3 pt-5 pb-3 md:w-56 md:p-4">
          <h2
            id="settings-title"
            className="px-3 text-xl font-semibold tracking-tight md:pt-2 md:pb-4"
          >
            Settings
          </h2>
          <nav
            aria-label="Settings"
            className="mt-3 flex gap-1 overflow-x-auto [scrollbar-width:none] md:mt-0 md:flex-col"
          >
            {SECTIONS.map((section) => (
              <button
                key={section.name}
                type="button"
                aria-current={section === current ? "true" : undefined}
                onClick={(event) => {
                  setCurrent(section);
                  event.currentTarget.scrollIntoView({
                    block: "nearest",
                    inline: "center",
                  });
                }}
                className="flex h-11 shrink-0 cursor-pointer items-center gap-2.5 rounded-xl px-3 text-sm font-medium text-quiet transition-colors -outline-offset-2 hover:text-foreground aria-[current]:bg-white aria-[current]:text-foreground aria-[current]:shadow-sm"
              >
                <section.icon
                  className="size-4.5"
                  strokeWidth={1.75}
                  aria-hidden
                />
                {section.name}
              </button>
            ))}
          </nav>
        </div>
        <section
          aria-label={current.name}
          className="min-h-0 flex-1 overflow-y-auto p-5 [scrollbar-width:thin] md:p-8 md:pr-16"
        >
          <current.Section {...saved} />
        </section>
      </div>
    </Dialog>
  );
}
