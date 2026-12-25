/** The top bar: the logo on the left, and on the right Sign up, or Connect and the user's avatar. */
import type { User } from "@/lib/auth";
import { SignUp } from "@/modules/auth/SignUp";
import { UserMenu } from "@/modules/auth/UserMenu";
import { Logo } from "@/modules/brand/Logo";
import { ConnectButton } from "@/modules/connections/ConnectButton";

type Props = { user?: User; error?: string; cameBack: boolean };

export function Header({ user, error, cameBack }: Props) {
  return (
    <header className="relative z-10 flex h-20 items-center justify-between px-5 md:px-8">
      <Logo className="h-9 md:h-10" />
      {user ? (
        <div className="flex items-center gap-3">
          <ConnectButton cameBack={cameBack} />
          <UserMenu user={user} />
        </div>
      ) : (
        <SignUp error={error} />
      )}
    </header>
  );
}
