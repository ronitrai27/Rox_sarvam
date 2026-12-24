/** The sign up dialog in the centre of the page: a calm lake on top, two ways in below. */
import Image from "next/image";
import { useEffect, useRef } from "react";
import { GoogleIcon } from "./GoogleIcon";
import lake from "./lake.webp";

type Props = {
  error?: string;
  onGoogle: () => void;
  onGuest: () => void;
  onClose: () => void;
};

export function SignUpDialog({ error, onGoogle, onGuest, onClose }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    dialog.current?.showModal();
  }, []);

  return (
    <dialog
      ref={dialog}
      closedby="any"
      onClose={onClose}
      aria-labelledby="sign-up-title"
      className="sign-up-dialog m-auto w-[min(26rem,calc(100vw-2rem))] overflow-hidden rounded-[2rem] bg-white text-foreground"
    >
      <Image
        src={lake}
        alt=""
        preload
        sizes="416px"
        className="aspect-[16/10] w-full object-cover"
      />
      <CloseButton onClick={() => dialog.current?.close()} />

      <div className="px-6 pt-7 pb-4 text-center">
        <h2
          id="sign-up-title"
          className="text-2xl font-semibold tracking-tight"
        >
          Stop putting it off
        </h2>
        <p className="mt-1.5 text-pretty text-quiet">
          Sign in and let ROX do it for you.
        </p>

        {error && (
          <p role="alert" className="mt-4 text-sm text-balance text-red-700">
            {error}
          </p>
        )}

        <button
          type="button"
          onClick={onGoogle}
          className="mt-7 flex h-13 w-full cursor-pointer items-center justify-center gap-3 rounded-full bg-foreground font-medium text-white transition-colors hover:bg-black/80"
        >
          <GoogleIcon />
          Continue with Google
        </button>
        <button
          type="button"
          onClick={onGuest}
          className="mt-1 h-13 w-full cursor-pointer rounded-full font-medium transition-colors hover:bg-black/5"
        >
          Continue as Guest
        </button>
      </div>
    </dialog>
  );
}

function CloseButton({ onClick }: { onClick: () => void }) {
  return (
    <button
      type="button"
      aria-label="Close"
      onClick={onClick}
      className="absolute top-3 right-3 grid size-10 cursor-pointer place-items-center rounded-full bg-black/25 text-white backdrop-blur-md transition-colors hover:bg-black/40"
    >
      <svg
        viewBox="0 0 16 16"
        className="size-4 stroke-current stroke-2"
        aria-hidden="true"
      >
        <path d="M3 3l10 10M13 3L3 13" strokeLinecap="round" />
      </svg>
    </button>
  );
}
