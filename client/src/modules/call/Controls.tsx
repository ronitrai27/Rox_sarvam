/** The buttons of a call: start, mute, end, and the language. Someone who is not signed in gets the sign up dialog instead. */
import type { ReactNode, RefObject } from "react";
import { SignUp } from "@/modules/auth/SignUp";
import { GlassButton } from "@/modules/brand/GlassButton";
import { LANGUAGES } from "./languages";
import type { CallView } from "./types";

type Props = {
  signedIn: boolean;
  view: CallView;
  microphone: RefObject<HTMLSpanElement | null>;
  language: string;
  onLanguage: (code: string) => void;
  onStart: () => void;
  onMute: () => void;
  onEnd: () => void;
};

export function Controls(props: Props) {
  const { signedIn, view, microphone, language } = props;
  const { onLanguage, onStart, onMute, onEnd } = props;

  return (
    <div className="pointer-events-auto flex flex-col items-center gap-3">
      <div className="flex h-14 items-center gap-4">
        {!signedIn && <SignUp>Start talking</SignUp>}
        {signedIn && view.status !== "on" && (
          <GlassButton
            onClick={onStart}
            disabled={view.status === "connecting"}
          >
            {view.status === "connecting" ? "Connecting" : "Start talking"}
          </GlassButton>
        )}
        {view.status === "on" && (
          <>
            <RoundButton
              label={view.muted ? "Unmute microphone" : "Mute microphone"}
              pressed={view.muted}
              fill={microphone}
              onClick={onMute}
            >
              <path d="M12 3a3 3 0 0 0-3 3v5a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3zM5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v3" />
              {view.muted && <path d="M4 4l16 16" />}
            </RoundButton>
            <RoundButton label="End call" onClick={onEnd}>
              <path d="M6 6l12 12M18 6L6 18" />
            </RoundButton>
          </>
        )}
      </div>
      <select
        aria-label="Language"
        value={language}
        onChange={(event) => onLanguage(event.target.value)}
        className="h-11 cursor-pointer rounded-full bg-transparent px-3 text-center text-quiet hover:text-foreground"
      >
        {Object.entries(LANGUAGES).map(([code, name]) => (
          <option key={code} value={code}>
            {name}
          </option>
        ))}
      </select>
    </div>
  );
}

type RoundButtonProps = {
  label: string;
  pressed?: boolean;
  fill?: RefObject<HTMLSpanElement | null>;
  onClick: () => void;
  children: ReactNode;
};

function RoundButton({
  label,
  pressed,
  fill,
  onClick,
  children,
}: RoundButtonProps) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      onClick={onClick}
      className={`relative grid size-14 cursor-pointer place-items-center overflow-hidden rounded-full transition-colors ${pressed ? "bg-foreground text-white" : "bg-black/5 hover:bg-black/10"}`}
    >
      {fill && !pressed && (
        <span
          ref={fill}
          aria-hidden="true"
          className="absolute inset-0 origin-bottom scale-y-0 bg-coral"
        />
      )}
      <svg
        viewBox="0 0 24 24"
        className="relative size-6 fill-none stroke-current stroke-2"
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden="true"
      >
        {children}
      </svg>
    </button>
  );
}
