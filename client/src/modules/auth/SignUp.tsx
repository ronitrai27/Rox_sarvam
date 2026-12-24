/** A button that opens the sign up dialog. It says "Sign up" unless you put other words inside. While signing in, the logo loader takes over. */
"use client";

import { type ReactNode, useState } from "react";
import { GlassButton } from "@/modules/brand/GlassButton";
import { Loader } from "@/modules/brand/Loader";
import { SignUpDialog } from "./SignUpDialog";
import { useSignIn } from "./useSignIn";

type Props = { error?: string; children?: ReactNode };

export function SignUp({ error: firstError, children = "Sign up" }: Props) {
  const [open, setOpen] = useState(Boolean(firstError));
  const { busy, error, google, guest } = useSignIn(firstError);

  return (
    <>
      <GlassButton onClick={() => setOpen(true)}>{children}</GlassButton>
      {busy && <Loader />}
      {open && !busy && (
        <SignUpDialog
          error={error}
          onGoogle={google}
          onGuest={guest}
          onClose={() => setOpen(false)}
        />
      )}
    </>
  );
}
