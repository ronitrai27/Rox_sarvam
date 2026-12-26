/** The app a line is about, with its logo when we have one. */
import { Globe, Monitor } from "lucide-react";
import Image from "next/image";
import { APPS } from "@/modules/connections/apps";

const OWN = {
  web: { name: "Web", icon: Globe },
  computer: { name: "Computer", icon: Monitor },
};

export function AppName({ slug }: { slug: string | null }) {
  if (!slug) return null;
  const own = OWN[slug as keyof typeof OWN];
  const app = APPS.find((one) => one.slug === slug);

  return (
    <span className="flex items-center gap-2">
      {own && <own.icon className="size-5 text-quiet" strokeWidth={1.75} />}
      {app && (
        <Image
          src={app.logo}
          alt=""
          width={20}
          height={20}
          className="size-5 object-contain"
        />
      )}
      {own?.name ?? app?.name ?? slug}
    </span>
  );
}
