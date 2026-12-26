/** Three filters, the search and the export button. The export holds exactly the lines that match. */
import { ChevronDown, Download, Search } from "lucide-react";
import { APPS } from "@/modules/connections/apps";
import { COLORS, type Filter } from "./types";

type Props = {
  filter: Filter;
  onChange: (news: Partial<Filter>) => void;
  onExport: () => void;
};

const apps = [
  ["web", "Web"],
  ["computer", "Computer"],
  ...APPS.flatMap(({ slug, name }) => (slug ? [[slug, name]] : [])),
];

export function Filters({ filter, onChange, onExport }: Props) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      <Choice
        label="User"
        value={filter.who}
        options={[
          ["You", "You"],
          ["ROX", "ROX"],
        ]}
        onChange={(who) => onChange({ who })}
      />
      <Choice
        label="Action"
        value={filter.action}
        options={Object.keys(COLORS).map((name) => [name, name])}
        onChange={(action) => onChange({ action })}
      />
      <Choice
        label="App"
        value={filter.app}
        options={apps}
        onChange={(app) => onChange({ app })}
      />
      <div className="flex w-full gap-2 lg:ml-auto lg:w-auto">
        <label className="relative min-w-0 flex-1 lg:w-64">
          <Search
            className="absolute top-3 left-3.5 size-5 text-quiet"
            strokeWidth={1.75}
            aria-hidden
          />
          <input
            type="search"
            aria-label="Search the log"
            placeholder="Search the log"
            value={filter.search}
            onChange={(event) => onChange({ search: event.target.value })}
            className="h-11 w-full rounded-full bg-white pr-4 pl-11 ring-1 ring-black/10 placeholder:text-quiet"
          />
        </label>
        <button
          type="button"
          onClick={onExport}
          className="flex h-11 shrink-0 cursor-pointer items-center gap-2 rounded-full bg-foreground px-4 font-medium text-white transition-colors hover:bg-black/80"
        >
          <Download className="size-4.5" strokeWidth={1.75} aria-hidden />
          Export CSV
        </button>
      </div>
    </div>
  );
}

type ChoiceProps = {
  label: string;
  value: string;
  options: string[][];
  onChange: (value: string) => void;
};

function Choice({ label, value, options, onChange }: ChoiceProps) {
  return (
    <span className="relative min-w-0 flex-1 sm:flex-none">
      <select
        aria-label={label}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className={`h-11 w-full cursor-pointer appearance-none truncate rounded-full py-0 pr-9 pl-4 text-sm font-medium ring-1 ${value ? "bg-foreground text-white ring-foreground" : "bg-white ring-black/10 hover:bg-black/5"}`}
      >
        <option value="">{label}</option>
        {options.map(([code, name]) => (
          <option key={code} value={code}>
            {name}
          </option>
        ))}
      </select>
      <ChevronDown
        className={`pointer-events-none absolute top-3.5 right-3 size-4 ${value ? "text-white" : "text-quiet"}`}
        aria-hidden
      />
    </span>
  );
}
