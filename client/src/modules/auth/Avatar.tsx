/** A guest is the ghost. Everyone else is their Google photo, or their first letter. */
import Image from "next/image";
import type { User } from "@/lib/auth";
import { Ghost } from "@/modules/brand/Ghost";

export function Avatar({ user }: { user: User }) {
  if (user.isAnonymous) return <Ghost className="size-11 rounded-full" />;

  if (user.image) {
    return (
      <Image
        src={user.image}
        alt=""
        width={44}
        height={44}
        className="rounded-full"
      />
    );
  }

  return (
    <span className="grid size-11 place-items-center rounded-full bg-foreground font-semibold text-white">
      {user.name.charAt(0).toUpperCase()}
    </span>
  );
}
