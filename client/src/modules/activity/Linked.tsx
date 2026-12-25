/** A text whose web addresses can be clicked. */
const ADDRESS = /(https?:\/\/[^\s<>()[\]]*[^\s<>()[\].,;:!?'"])/;

export function Linked({ children }: { children: string }) {
  return children.split(ADDRESS).map((part, place) =>
    place % 2 ? (
      <a
        // biome-ignore lint/suspicious/noArrayIndexKey: the text never changes its order
        key={place}
        href={part}
        target="_blank"
        rel="noopener noreferrer"
        className="underline decoration-coral underline-offset-2"
      >
        {new URL(part).hostname.replace("www.", "")}
      </a>
    ) : (
      part
    ),
  );
}
