import { useEffect, useRef, type ReactNode } from "react";

const FIRST_CONTROL = "a[href], button:not([disabled]), input:not([disabled])";

/**
 * A modal dialog on the native <dialog> element. The browser keeps the focus inside it and makes the
 * rest of the page inert. Escape asks for a close through onClose, so the parent's state stays the one
 * source of whether the dialog is open. When it closes, the focus goes back to what opened it.
 */
export function Dialog({
  titleId,
  onClose,
  children,
}: Readonly<{ titleId: string; onClose: () => void; children: ReactNode }>) {
  const element = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = element.current;
    const opener = document.activeElement;
    dialog?.showModal();
    dialog?.querySelector<HTMLElement>(FIRST_CONTROL)?.focus();
    return () => {
      dialog?.close();
      if (opener instanceof HTMLElement) opener.focus();
    };
  }, []);

  return (
    <dialog
      ref={element}
      className="dialog"
      aria-labelledby={titleId}
      onCancel={(event) => {
        event.preventDefault(); // the parent closes it, which unmounts this and closes the dialog
        onClose();
      }}
    >
      {children}
    </dialog>
  );
}
