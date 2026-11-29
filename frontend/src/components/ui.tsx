import { useEffect, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { AlertCircle, Search, BookOpen, LoaderCircle } from "lucide-react";
import { ApiError } from "../api/client";

export const paperPath = (id: string) =>
  `/paper?${new URLSearchParams({ id })}`;
export const dateLabel = (value: string) =>
  new Date(value).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
export function PageHeading({
  eyebrow,
  title,
  description,
  children,
}: {
  eyebrow: string;
  title: string;
  description: string;
  children?: ReactNode;
}) {
  return (
    <header className="page-heading">
      <div>
        <p className="eyebrow">{eyebrow}</p>
        <h1>{title}</h1>
        <p className="subtitle">{description}</p>
      </div>
      {children}
    </header>
  );
}
export function Loading({
  label = "Loading your research…",
}: {
  label?: string;
}) {
  return (
    <div className="loading" role="status">
      <LoaderCircle className="spin" size={22} />
      {label}
    </div>
  );
}
export function ErrorNotice({
  error,
  retry,
}: {
  error: unknown;
  retry?: () => void;
}) {
  const [now, setNow] = useState(Date.now());
  const retryAt = error instanceof ApiError ? error.retryAt : 0;
  useEffect(() => {
    if (retryAt <= Date.now()) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [retryAt]);
  if (!error) return null;
  const seconds = Math.max(0, Math.ceil((retryAt - now) / 1000));
  return (
    <div className="error-notice" role="alert">
      <AlertCircle size={20} />
      <div>
        <p>
          {error instanceof Error
            ? error.message
            : "Something went wrong. Please try again."}
        </p>
        {error instanceof ApiError && error.status === 401 && (
          <Link to="/sign-in?reauth=true">Sign in again</Link>
        )}
        {retry && (
          <button
            className="text-button"
            disabled={seconds > 0}
            onClick={retry}
          >
            {seconds ? `Try again in ${seconds}s` : "Try again"}
          </button>
        )}
      </div>
    </div>
  );
}
export function Empty({
  title,
  children,
  search = false,
}: {
  title: string;
  children: ReactNode;
  search?: boolean;
}) {
  const Icon = search ? Search : BookOpen;
  return (
    <div className="empty">
      <span className="empty-icon">
        <Icon size={28} strokeWidth={1.5} />
      </span>
      <h2>{title}</h2>
      <div>{children}</div>
    </div>
  );
}
export function Pagination({
  page,
  hasNext,
  onChange,
  totalPages,
}: {
  page: number;
  hasNext: boolean;
  onChange: (page: number) => void;
  totalPages?: number;
}) {
  if (page === 1 && !hasNext) return null;
  return (
    <nav className="pagination" aria-label="Pagination">
      <button
        className="button secondary"
        disabled={page <= 1}
        onClick={() => onChange(page - 1)}
      >
        Previous
      </button>
      <span>
        Page {page}
        {totalPages ? ` of ${totalPages.toLocaleString()}` : ""}
      </span>
      <button
        className="button secondary"
        disabled={!hasNext}
        onClick={() => onChange(page + 1)}
      >
        Next
      </button>
    </nav>
  );
}
export function ConfirmDialog({
  title,
  children,
  onConfirm,
  onCancel,
  pending,
}: {
  title: string;
  children: ReactNode;
  onConfirm: () => void;
  onCancel: () => void;
  pending: boolean;
}) {
  // A native dialog provides focus trapping, Escape handling, and inert background content.
  const [dialog, setDialog] = useState<HTMLDialogElement | null>(null);
  useEffect(() => {
    dialog?.showModal();
    return () => dialog?.close();
  }, [dialog]);
  return (
    <dialog
      ref={setDialog}
      className="confirm-dialog"
      aria-labelledby="confirm-title"
      onCancel={(event) => {
        if (pending) event.preventDefault();
        else onCancel();
      }}
    >
      <h2 id="confirm-title">{title}</h2>
      <p>{children}</p>
      <div className="actions">
        <button
          className="button secondary"
          autoFocus
          disabled={pending}
          onClick={onCancel}
        >
          Cancel
        </button>
        <button
          className="button danger"
          disabled={pending}
          onClick={onConfirm}
        >
          {pending ? "Working…" : "Confirm"}
        </button>
      </div>
    </dialog>
  );
}
