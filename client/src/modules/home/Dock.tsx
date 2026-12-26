/** The floating glass menu on the left. On phones and tablets it stays closed behind a menu icon. Home and the audit log are pages, Settings and Connections open a dialog; the others do not exist yet. */
"use client";

import {
  History,
  House,
  ListTodo,
  Menu,
  Plug,
  ScrollText,
  Settings,
  X,
} from "lucide-react";
import { useState } from "react";
import { ConnectionsDialog } from "@/modules/connections/ConnectionsDialog";
import { SettingsDialog } from "@/modules/settings/SettingsDialog";
import { DockItem } from "./DockItem";

export function Dock({ page }: { page: "home" | "audit" }) {
  const [open, setOpen] = useState(false);
  const [dialog, setDialog] = useState<"settings" | "connections">();
  const close = () => setDialog(undefined);

  return (
    <>
      <nav
        aria-label="Main menu"
        className="pointer-events-none fixed top-20 left-5 z-10 flex flex-col items-start gap-3 md:left-8 lg:bottom-4 lg:justify-center"
      >
        <button
          type="button"
          aria-label={open ? "Close menu" : "Open menu"}
          aria-expanded={open}
          onClick={() => setOpen(!open)}
          className="pointer-events-auto grid size-11 cursor-pointer place-items-center rounded-full bg-white shadow-lg shadow-black/5 ring-1 ring-black/5 lg:hidden"
        >
          {open ? (
            <X className="size-5" strokeWidth={1.75} aria-hidden />
          ) : (
            <Menu className="size-5" strokeWidth={1.75} aria-hidden />
          )}
        </button>
        <ul
          className={`glass-dock pointer-events-auto flex-col gap-1 p-1 lg:flex lg:gap-1.5 lg:p-1.5 ${open ? "flex" : "hidden"}`}
        >
          <DockItem
            name="Home"
            icon={House}
            href="/home"
            current={page === "home"}
          />
          <DockItem
            name="Audit log"
            icon={ScrollText}
            href="/audit"
            current={page === "audit"}
          />
          <DockItem name="History" icon={History} />
          <DockItem name="To-Do" icon={ListTodo} />
          <DockItem
            name="Settings"
            icon={Settings}
            onClick={() => setDialog("settings")}
          />
          <DockItem
            name="Connections"
            icon={Plug}
            onClick={() => setDialog("connections")}
          />
        </ul>
      </nav>
      {dialog === "settings" && <SettingsDialog onClose={close} />}
      {dialog === "connections" && <ConnectionsDialog onClose={close} />}
    </>
  );
}
