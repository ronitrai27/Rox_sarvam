/** Reads the live events from the gateway. After a lost connection it goes on from the last event it saw. */
import { gateway } from "@/lib/gateway";

const TRY_AGAIN_MS = 1500;

export async function followEvents(
  signal: AbortSignal,
  // biome-ignore lint/suspicious/noExplicitAny: the three kinds of messages have different shapes
  hear: (name: string, data: any) => void,
  setOnline: (online: boolean) => void,
) {
  let last = 0;

  while (!signal.aborted) {
    try {
      const path = `/v1/events?after=${last}`;
      const answer = await gateway("GET", path, { signal });
      setOnline(true);
      for await (const [name, data] of messages(answer)) {
        if (name === "step") last = data.id;
        hear(name, data);
      }
    } catch {
      if (!signal.aborted) setOnline(false);
    }
    await new Promise((done) => setTimeout(done, TRY_AGAIN_MS));
  }
}

async function* messages(answer: Response) {
  const reader = answer.body?.pipeThrough(new TextDecoderStream()).getReader();
  let text = "";
  while (reader) {
    const { done, value } = await reader.read();
    if (done) return;
    const parts = (text + value).split("\n\n");
    text = parts.pop() ?? "";
    for (const part of parts) {
      const name = part.match(/^event: ?(.*)$/m)?.[1];
      const data = part.match(/^data: ?(.*)$/m)?.[1];
      if (name && data) yield [name, JSON.parse(data)] as const;
    }
  }
}
