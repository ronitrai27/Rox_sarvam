/** Asks the Rust gateway to start a call. It answers with the address and key of a voice room. */
import { authClient } from "@/lib/auth-client";

const GATEWAY = process.env.NEXT_PUBLIC_GATEWAY_URL ?? "http://localhost:8080";

const PROBLEMS: Record<number, string> = {
  401: "Your login has ended. Log out, sign in again, then start.",
  429: "ROX is on too many calls right now. Try again in a few minutes.",
  502: "ROX's voice isn't running right now. Try again in a little while.",
};

export class CallProblem extends Error {}

export async function askForRoom(
  language: string,
): Promise<{ url: string; token: string }> {
  const { data } = await authClient.token();
  if (!data) throw new CallProblem(PROBLEMS[401]);

  const answer = await fetch(`${GATEWAY}/v1/calls`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${data.token}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ language }),
  }).catch(() => {
    throw new CallProblem("Can't reach ROX. Check your connection, try again.");
  });

  if (!answer.ok) {
    throw new CallProblem(
      PROBLEMS[answer.status] ?? "Something went wrong. Try again.",
    );
  }
  return answer.json();
}

export function explain(error: unknown) {
  if (error instanceof CallProblem) return error.message;
  const name = error instanceof Error ? error.name : "";
  if (name === "NotAllowedError") {
    return "The microphone is blocked. Allow it in your browser, then start again.";
  }
  if (name === "NotFoundError") {
    return "No microphone found. Plug one in, then start again.";
  }
  return "The call could not start. Try again.";
}
