"use client";

import { useEffect, useRef, type ReactNode } from "react";

/** A modal dialog: it keeps focus inside and closes on Escape through `onClose`. */
export function Dialog({ label, onClose, className = "", children }: { label: string; onClose: () => void; className?: string; children: ReactNode }) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    // React runs effects twice in development; opening an open dialog throws.
    if (!dialogRef.current?.open) dialogRef.current?.showModal();
  }, []);
  return <dialog ref={dialogRef} className={`dialog ${className}`} aria-label={label} onCancel={(event) => { event.preventDefault(); onClose(); }}>
    {children}
  </dialog>;
}

/** Asks before a permanent change. Cancel has the focus first, so Enter never deletes by accident. */
export function ConfirmDialog({ title, body, confirmLabel, busy, onConfirm, onCancel }: { title: string; body: string; confirmLabel: string; busy: boolean; onConfirm: () => void; onCancel: () => void }) {
  return <Dialog label={title} onClose={() => { if (!busy) onCancel(); }}>
    <h2 className="dialog-title">{title}</h2>
    <p className="dialog-body" dir="auto">{body}</p>
    <div className="dialog-actions">
      <button type="button" className="button-quiet" onClick={onCancel} disabled={busy}>Cancel</button>
      <button type="button" className="button-danger" onClick={onConfirm} aria-busy={busy}>{confirmLabel}</button>
    </div>
  </Dialog>;
}
