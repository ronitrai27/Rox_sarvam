/** The place for what ROX remembers. It is empty for now. */
import { Brain } from "lucide-react";
import { Title } from "./Title";

export function Memory() {
  return (
    <>
      <Title name="Memory">What ROX remembers about you.</Title>
      <div className="mt-5 grid justify-items-center gap-3 rounded-2xl bg-stone-50 px-5 py-14 text-center">
        <Brain className="size-7 text-quiet" strokeWidth={1.5} aria-hidden />
        <p className="text-sm text-quiet">Nothing here yet.</p>
      </div>
    </>
  );
}
