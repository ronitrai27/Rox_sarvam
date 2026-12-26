/** What ROX can work with: its own two tools, and the user's apps, which can be connected and disconnected here. */
import { Globe, Monitor } from "lucide-react";
import { AppList } from "@/modules/connections/AppList";
import { Title } from "./Title";

const OWN = [
  { name: "Web search", icon: Globe },
  { name: "Its own computer", icon: Monitor },
];

export function Tools() {
  return (
    <>
      <Title name="Tools">
        What ROX can work with. Disconnect an app and ROX can no longer open it.
      </Title>
      <ul className="mt-5 grid gap-x-8 md:grid-cols-2">
        {OWN.map(({ name, icon: Icon }) => (
          <li key={name} className="flex h-13 items-center gap-3">
            <Icon className="size-7 p-0.5" strokeWidth={1.5} aria-hidden />
            <p className="flex-1 text-sm font-medium">{name}</p>
            <span className="text-sm text-quiet">Built in</span>
          </li>
        ))}
      </ul>
      <AppList />
    </>
  );
}
