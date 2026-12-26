/** The audit log page: everything the user and ROX did. Without a login there is nothing to show, so it asks for one. */
import type { Metadata } from "next";
import { headers } from "next/headers";
import { auth } from "@/lib/auth";
import { AuditLog } from "@/modules/audit/AuditLog";
import { SignUp } from "@/modules/auth/SignUp";
import { Dock } from "@/modules/home/Dock";
import { Header } from "@/modules/home/Header";

export const metadata: Metadata = { title: "Audit log | ROX" };

export default async function AuditPage() {
  const session = await auth.api.getSession({ headers: await headers() });

  return (
    <div className="flex h-dvh flex-col">
      <Header user={session?.user} cameBack={false} />
      <Dock page="audit" />
      {session ? (
        <AuditLog user={session.user} />
      ) : (
        <main className="grid flex-1 place-content-center justify-items-center gap-4 px-5 text-center">
          <h1 className="text-2xl font-semibold tracking-tight">Audit log</h1>
          <p className="text-quiet">Sign in to see what ROX did for you.</p>
          <SignUp />
        </main>
      )}
    </div>
  );
}
