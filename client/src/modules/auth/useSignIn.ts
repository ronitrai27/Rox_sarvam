/** The two ways in, Google and guest, with a busy flag and an error message people can read.
 * Guest login asks for the session first, because that clears an expired cookie that would block the new one. */
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { authClient } from "@/lib/auth-client";
import { errorMessage } from "./errors";

type Result = { error: { code?: string } | null };

export function useSignIn(firstError?: string) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(firstError && errorMessage(firstError));

  useEffect(() => {
    const stopWaiting = () => setBusy(false);
    window.addEventListener("pageshow", stopWaiting);
    return () => window.removeEventListener("pageshow", stopWaiting);
  }, []);

  async function run(signIn: () => Promise<Result>) {
    setBusy(true);
    setError(undefined);
    const result = await signIn().catch(() => ({ error: { code: "OFFLINE" } }));
    if (result.error) {
      setError(errorMessage(result.error.code));
      setBusy(false);
    }
    return !result.error;
  }

  const google = () =>
    run(() =>
      authClient.signIn.social({
        provider: "google",
        callbackURL: "/home",
        errorCallbackURL: "/home",
      }),
    );

  const guest = async () => {
    const signedIn = await run(async () => {
      await authClient.getSession();
      return authClient.signIn.anonymous();
    });
    if (signedIn) router.refresh();
  };

  return { busy, error, google, guest };
}
