/** The signed-in user's avatar, and the small menu it opens. */
"use client";

import { useRouter } from "next/navigation";
import type { User } from "@/lib/auth";
import { authClient } from "@/lib/auth-client";
import { Loader } from "@/modules/brand/Loader";
import { Avatar } from "./Avatar";
import { useSignIn } from "./useSignIn";

const itemStyle =
  "h-11 w-full cursor-pointer rounded-xl px-3 text-left font-medium transition-colors hover:bg-black/5";

export function UserMenu({ user }: { user: User }) {
  const router = useRouter();
  const { busy, error, google } = useSignIn();

  async function logOut() {
    await authClient.signOut();
    router.refresh();
  }

  return (
    <>
      <button
        type="button"
        popoverTarget="user-menu"
        aria-label={`Account: ${user.name}`}
        className="size-11 cursor-pointer rounded-full"
      >
        <Avatar user={user} />
      </button>

      <div
        id="user-menu"
        popover="auto"
        className="fixed inset-auto top-18 right-5 w-60 rounded-2xl bg-white p-2 text-foreground shadow-xl shadow-black/10 ring-1 ring-black/5 md:right-8"
      >
        <p className="truncate px-3 py-2 text-quiet">{user.name}</p>
        {error && (
          <p role="alert" className="px-3 pb-2 text-sm text-red-700">
            {error}
          </p>
        )}
        {user.isAnonymous && (
          <button type="button" onClick={google} className={itemStyle}>
            Continue with Google
          </button>
        )}
        <button type="button" onClick={logOut} className={itemStyle}>
          Log out
        </button>
        {busy && <Loader />}
      </div>
    </>
  );
}
