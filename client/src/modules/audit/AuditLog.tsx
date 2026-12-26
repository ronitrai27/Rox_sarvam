/** The audit log: filters, search and export on top, the table below. Only the table scrolls. */
"use client";

import { useState } from "react";
import type { User } from "@/lib/auth";
import { LoadingCreature } from "@/modules/brand/Loader";
import { AuditTable } from "./AuditTable";
import { Filters } from "./Filters";
import { LineDialog } from "./LineDialog";
import type { Line } from "./types";
import { useAudit } from "./useAudit";

export function AuditLog({ user }: { user: User }) {
  const audit = useAudit();
  const [open, setOpen] = useState<Line>();
  const { lines, problem, filter } = audit;
  const filtered = Object.values(filter).some(Boolean);

  return (
    <main className="mx-auto flex min-h-0 w-full max-w-7xl flex-1 flex-col gap-4 px-5 pb-5 md:px-8 md:pb-8 lg:pl-28">
      <h1 className="flex h-11 items-center pl-14 text-2xl font-semibold tracking-tight lg:pl-0">
        Audit log
      </h1>
      <Filters
        filter={filter}
        onChange={audit.change}
        onExport={audit.download}
      />
      {problem && (
        <p role="alert" className="text-sm text-red-700">
          {problem}{" "}
          <button
            type="button"
            onClick={audit.again}
            className="cursor-pointer font-medium underline"
          >
            Try again
          </button>
        </p>
      )}
      <div
        aria-busy={audit.busy}
        className="relative min-h-0 flex-1 overflow-y-auto rounded-2xl bg-white ring-1 ring-black/10 [scrollbar-width:thin]"
      >
        {!lines && !problem && (
          <div className="absolute inset-0 grid place-items-center">
            <LoadingCreature />
          </div>
        )}
        {lines && lines.length > 0 && (
          <AuditTable lines={lines} user={user} onOpen={setOpen} />
        )}
        {lines?.length === 0 && (
          <div className="absolute inset-0 grid place-content-center justify-items-center gap-3 p-6 text-center">
            <p className="text-quiet">
              {filtered
                ? "Nothing matches this filter."
                : "Nothing here yet. Everything you and ROX do will be listed here."}
            </p>
            {filtered && (
              <button
                type="button"
                onClick={audit.clear}
                className="h-10 cursor-pointer rounded-full bg-black/5 px-4 text-sm font-medium hover:bg-black/10"
              >
                Clear the filter
              </button>
            )}
          </div>
        )}
        {audit.more && (
          <button
            type="button"
            onClick={audit.older}
            disabled={audit.busy}
            className="h-14 w-full cursor-pointer text-sm font-medium text-quiet hover:text-foreground disabled:opacity-50"
          >
            {audit.busy ? "Loading" : "Show older"}
          </button>
        )}
      </div>
      {open && <LineDialog line={open} onClose={() => setOpen(undefined)} />}
    </main>
  );
}
