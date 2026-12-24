/** The floating glass menu on the left. Home is this page and Connections opens its dialog; the other pages do not exist yet. */
"use client";

import {
  History,
  House,
  ListTodo,
  Plug,
  ScrollText,
  Settings,
} from "lucide-react";
import { useState } from "react";
import { ConnectionsDialog } from "@/modules/connections/ConnectionsDialog";
import { DockItem } from "./DockItem";

export function Dock() {
  const [connecting, setConnecting] = useState(false);

  return (
    <nav
      aria-label="Main menu"
      className="pointer-events-none fixed top-20 bottom-4 left-3 portrait:bottom-[42%] z-10 flex items-center md:left-8"
    >
      <ul className="glass-dock pointer-events-auto flex flex-col gap-1 p-1 md:gap-1.5 md:p-1.5">
        <DockItem name="Home" icon={House} current />
        <DockItem name="Audit log" icon={ScrollText} />
        <DockItem name="History" icon={History} />
        <DockItem name="To-Do" icon={ListTodo} />
        <DockItem name="Settings" icon={Settings} />
        <DockItem
          name="Connections"
          icon={Plug}
          onClick={() => setConnecting(true)}
        />
      </ul>
      {connecting && <ConnectionsDialog onClose={() => setConnecting(false)} />}
    </nav>
  );
}
