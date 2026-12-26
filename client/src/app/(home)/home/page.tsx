/** Where the agent lives: the header, the menu, and ROX itself. */
import { headers } from "next/headers";
import { auth } from "@/lib/auth";
import { Agent } from "@/modules/call/Agent";
import { Dock } from "@/modules/home/Dock";
import { Header } from "@/modules/home/Header";

export default async function HomePage({ searchParams }: PageProps<"/home">) {
  const session = await auth.api.getSession({ headers: await headers() });
  const { error, connected } = await searchParams;

  return (
    <>
      <Header
        user={session?.user}
        error={error?.toString()}
        cameBack={Boolean(connected)}
      />
      <Dock page="home" />
      <Agent signedIn={Boolean(session)} />
    </>
  );
}
