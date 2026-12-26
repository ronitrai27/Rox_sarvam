/** Every app with its Connect or Disconnect button. The connections dialog and the settings both show it. */
import { LoadingCreature } from "@/modules/brand/Loader";
import { AppRow } from "./AppRow";
import { APPS } from "./apps";
import { useConnections } from "./useConnections";

export function AppList() {
  const { connected, busy, problem, load, connect, disconnect } =
    useConnections();

  return (
    <>
      {problem && (
        <p role="alert" className="mt-3 text-sm text-red-700">
          {problem}{" "}
          {!connected && (
            <button
              type="button"
              onClick={load}
              className="cursor-pointer font-medium underline"
            >
              Try again
            </button>
          )}
        </p>
      )}
      <div className="relative mt-3">
        {!connected && !problem && (
          <div className="absolute inset-0 grid place-items-center">
            <LoadingCreature />
          </div>
        )}
        <ul
          className={`grid gap-x-8 md:grid-cols-2 ${connected ? "" : "invisible"}`}
        >
          {APPS.map((app) => (
            <AppRow
              key={app.name}
              app={app}
              connected={Boolean(app.slug && connected?.includes(app.slug))}
              busy={Boolean(app.slug) && busy === app.slug}
              disabled={Boolean(busy)}
              onConnect={connect}
              onDisconnect={disconnect}
            />
          ))}
        </ul>
      </div>
    </>
  );
}
