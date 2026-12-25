/** Asks the Rust gateway to start a call. It answers with the address and key of a voice room. */
import { gateway, Problem } from "@/lib/gateway";

const problems = {
  429: "ROX is on too many calls right now. Try again in a few minutes.",
  502: "ROX's voice isn't running right now. Try again in a little while.",
};

export async function askForRoom(
  language: string,
): Promise<{ url: string; token: string }> {
  const body = { language };
  const answer = await gateway("POST", "/v1/calls", { body, problems });
  return answer.json();
}

export function explain(error: unknown) {
  if (error instanceof Problem) return error.message;
  const name = error instanceof Error ? error.name : "";
  if (name === "NotAllowedError") {
    return "The microphone is blocked. Allow it in your browser, then start again.";
  }
  if (name === "NotFoundError") {
    return "No microphone found. Plug one in, then start again.";
  }
  return "The call could not start. Try again.";
}
