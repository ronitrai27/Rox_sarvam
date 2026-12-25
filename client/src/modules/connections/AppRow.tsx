/** One app in the dialog: its logo, its name, and Connect or Disconnect. Apps without a login page yet say "Coming soon". */
import Image from "next/image";
import type { App } from "./apps";

type Props = {
  app: App;
  connected: boolean;
  busy: boolean;
  disabled: boolean;
  onConnect: (slug: string) => void;
  onDisconnect: (slug: string) => void;
};

export function AppRow(props: Props) {
  const { app, connected, busy, disabled, onConnect, onDisconnect } = props;
  const { slug } = app;
  const action = connected ? "Disconnect" : "Connect";

  return (
    <li className="flex h-13 items-center gap-3">
      <Image
        src={app.logo}
        alt=""
        width={28}
        height={28}
        className="size-7 rounded-md object-contain"
      />
      <div className="min-w-0 flex-1">
        <p className="truncate text-sm font-medium">{app.name}</p>
        {connected && <p className="text-xs text-green-700">Connected</p>}
      </div>
      {slug ? (
        <button
          type="button"
          aria-label={`${action} ${app.name}`}
          disabled={disabled}
          onClick={() => (connected ? onDisconnect(slug) : onConnect(slug))}
          className={`h-10 cursor-pointer rounded-full px-4 text-sm font-medium transition-colors hover:bg-black/10 disabled:cursor-default disabled:opacity-50 ${connected ? "text-quiet" : "bg-black/5"}`}
        >
          {busy ? "One moment" : action}
        </button>
      ) : (
        <span className="text-sm text-quiet">Coming soon</span>
      )}
    </li>
  );
}
