/** Alt and R, or Option and R on a Mac, starts a call and ends it again. */
import { useEffect, useEffectEvent } from "react";

export const TALK_KEY = "R";

export function useTalkKey(onPress: () => void) {
  const press = useEffectEvent(onPress);

  useEffect(() => {
    function listen(event: KeyboardEvent) {
      const alone = event.altKey && !event.ctrlKey && !event.metaKey;
      if (!alone || event.shiftKey || event.repeat) return;
      if (event.code !== `Key${TALK_KEY}`) return;
      event.preventDefault();
      press();
    }
    window.addEventListener("keydown", listen);
    return () => window.removeEventListener("keydown", listen);
  }, []);
}
