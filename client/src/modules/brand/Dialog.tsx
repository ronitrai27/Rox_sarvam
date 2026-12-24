/** A dialog in the centre of the page, with a round close button over its picture. */
import { X } from "lucide-react";
import { type ReactNode, useEffect, useRef } from "react";

type Props = {
  titleId: string;
  className: string;
  onClose: () => void;
  children: ReactNode;
};

export function Dialog({ titleId, className, onClose, children }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    dialog.current?.showModal();
  }, []);

  return (
    <dialog
      ref={dialog}
      closedby="any"
      onClose={onClose}
      aria-labelledby={titleId}
      className={`dialog m-auto overflow-hidden rounded-[2rem] bg-white text-foreground ${className}`}
    >
      {children}
      <button
        type="button"
        aria-label="Close"
        onClick={() => dialog.current?.close()}
        className="absolute top-3 right-3 grid size-10 cursor-pointer place-items-center rounded-full bg-black/25 text-white backdrop-blur-md transition-colors hover:bg-black/40"
      >
        <X className="size-5" aria-hidden />
      </button>
    </dialog>
  );
}
