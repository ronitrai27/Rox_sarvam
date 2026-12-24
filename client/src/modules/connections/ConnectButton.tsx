/** The Connect button in the header. It opens the connections dialog. */
"use client";

import { useState } from "react";
import { GlassButton } from "@/modules/brand/GlassButton";
import { ConnectionsDialog } from "./ConnectionsDialog";

export function ConnectButton() {
  const [open, setOpen] = useState(false);

  return (
    <>
      <GlassButton onClick={() => setOpen(true)}>Connect</GlassButton>
      {open && <ConnectionsDialog onClose={() => setOpen(false)} />}
    </>
  );
}
