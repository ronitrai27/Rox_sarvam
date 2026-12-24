/** The sign up dialog in the centre of the page: a calm lake on top, two ways in below. */
import Image from "next/image";
import { Dialog } from "@/modules/brand/Dialog";
import { GoogleIcon } from "./GoogleIcon";
import lake from "./lake.webp";

type Props = {
  error?: string;
  onGoogle: () => void;
  onGuest: () => void;
  onClose: () => void;
};

export function SignUpDialog({ error, onGoogle, onGuest, onClose }: Props) {
  return (
    <Dialog
      titleId="sign-up-title"
      onClose={onClose}
      className="w-[min(26rem,calc(100vw-2rem))]"
    >
      <Image
        src={lake}
        alt=""
        preload
        sizes="416px"
        className="aspect-[16/10] w-full object-cover"
      />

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
    </Dialog>
  );
}
