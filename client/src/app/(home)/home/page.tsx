/** Where the agent lives: the header, and ROX itself. */
import { headers } from "next/headers";
import { auth } from "@/lib/auth";
import { Agent } from "@/modules/call/Agent";
import { Header } from "@/modules/home/Header";

export default async function HomePage({ searchParams }: PageProps<"/home">) {
  const session = await auth.api.getSession({ headers: await headers() });
  const { error } = await searchParams;

  return (
    <>
      <Header user={session?.user} error={error?.toString()} />
      <Agent signedIn={Boolean(session)} />
    </>
  );
}
