/** The top bar: the logo on the left, and Sign up or the user's avatar on the right. */
import type { User } from "@/lib/auth";
import { SignUp } from "@/modules/auth/SignUp";
import { UserMenu } from "@/modules/auth/UserMenu";
import { Logo } from "@/modules/brand/Logo";

export function Header({ user, error }: { user?: User; error?: string }) {
  return (
    <header className="relative z-10 flex h-20 items-center justify-between px-5 md:px-8">
      <Logo className="h-9 md:h-10" />
      {user ? <UserMenu user={user} /> : <SignUp error={error} />}
    </header>
  );
}
