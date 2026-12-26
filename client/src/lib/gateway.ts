/** Calls the Rust gateway as the signed-in user. When it fails, `Problem` says why in words the user can read. */
import { authClient } from "./auth-client";

const GATEWAY = process.env.NEXT_PUBLIC_GATEWAY_URL ?? "http://localhost:8080";
const LOGIN_ENDED = "You are signed out. Sign in, then try again.";

export class Problem extends Error {}

export async function gateway(
  method: "GET" | "POST" | "PUT" | "DELETE",
  path: string,
  {
    body,
    problems = {},
    signal,
  }: {
    body?: object;
    problems?: Record<number, string>;
    signal?: AbortSignal;
  },
): Promise<Response> {
  const { data } = await authClient.token();
  if (!data) throw new Problem(LOGIN_ENDED);

  const answer = await fetch(GATEWAY + path, {
    method,
    headers: {
      Authorization: `Bearer ${data.token}`,
      "Content-Type": "application/json",
    },
    body: body && JSON.stringify(body),
    signal,
  }).catch(() => {
    throw new Problem("Can't reach ROX. Check your connection, try again.");
  });

  if (answer.status === 401) throw new Problem(LOGIN_ENDED);
  if (!answer.ok) {
    throw new Problem(
      problems[answer.status] ?? "Something went wrong. Try again.",
    );
  }
  return answer;
}
