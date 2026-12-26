/** The heading of one section, with a sentence on what it is for. */
export function Title({ name, children }: { name: string; children: string }) {
  return (
    <header>
      <h3 className="text-lg font-semibold tracking-tight">{name}</h3>
      <p className="mt-1 text-sm text-pretty text-quiet">{children}</p>
    </header>
  );
}
