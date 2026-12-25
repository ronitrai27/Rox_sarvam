/** The Connect button in the header. It opens the connections dialog, also when the user comes back from an app's login. */
"use client";

import { useEffect, useState } from "react";
import { GlassButton } from "@/modules/brand/GlassButton";
import { ConnectionsDialog } from "./ConnectionsDialog";

export function ConnectButton({ cameBack }: { cameBack: boolean }) {
  const [open, setOpen] = useState(cameBack);

  useEffect(() => {
    if (cameBack) window.history.replaceState(null, "", "/home");
  }, [cameBack]);

  return (
    <>
      <GlassButton onClick={() => setOpen(true)}>Connect</GlassButton>
      {open && <ConnectionsDialog onClose={() => setOpen(false)} />}
    </>
  );
}
