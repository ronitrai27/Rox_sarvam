/** A line of the call that appears word by word. Words already on the page stay still, so live speech grows without flicker. */
import { Fragment } from "react";

type Props = { text: string; wordDelay?: number };

export function SmoothText({ text, wordDelay = 0 }: Props) {
  const words = text
    .split(/\s+/)
    .filter(Boolean)
    .map((word, place) => ({ word, place }));

  return words.map(({ word, place }) => (
    <Fragment key={place}>
      <span
        className="caption-word inline-block"
        style={{ animationDelay: `${place * wordDelay}ms` }}
      >
        {word}
      </span>{" "}
    </Fragment>
  ));
}
