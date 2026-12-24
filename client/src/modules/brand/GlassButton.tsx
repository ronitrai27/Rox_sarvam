/** A dark glass pill that glows in the logo's coral along its lower edge. */
import type { ComponentProps } from "react";

export function GlassButton(props: ComponentProps<"button">) {
  return <button type="button" {...props} className="glass-button" />;
}
