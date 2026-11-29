import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Bookmark, Check, ExternalLink, FileText } from "lucide-react";
import { useAuth } from "../auth/AuthProvider";
import { api } from "../api/client";
import { useAction, useResource } from "../api/hooks";
import type { Paper } from "../types";
import { Discussion } from "../components/Discussion";
import {
  Empty,
  ErrorNotice,
  Loading,
  dateLabel,
  paperPath,
} from "../components/ui";

function PersonalPaperActions({ paper }: { paper: Paper }) {
  const { user } = useAuth();
  const status = useResource<{ saved: boolean }>(
    user
      ? `/favorites/status?${new URLSearchParams({ paper_id: paper.id })}`
      : null,
    true,
  );
  const action = useAction();
  const [historyError, setHistoryError] = useState<unknown>();
  useEffect(() => {
    if (!user) return;
    const controller = new AbortController();
    void api("/history", {
      method: "POST",
      authenticated: true,
      body: { paper_id: paper.id },
      signal: controller.signal,
    }).catch((error) => {
      if (!controller.signal.aborted) setHistoryError(error);
    });
    return () => controller.abort();
  }, [paper.id, user]);
  if (!user)
    return (
      <Link
        className="button secondary full-width"
        to={`/sign-in?${new URLSearchParams({ next: paperPath(paper.id) })}`}
      >
        <Bookmark size={18} />
        Sign in to save
      </Link>
    );
  const saved = status.data?.saved;
  return (
    <>
      <button
        className={`button ${saved ? "saved-button" : "secondary"} full-width`}
        disabled={action.pending || status.loading || !status.data}
        onClick={() =>
          void action.run(async () => {
            await api(
              saved
                ? `/favorites?${new URLSearchParams({ paper_id: paper.id })}`
                : "/favorites",
              {
                method: saved ? "DELETE" : "PUT",
                authenticated: true,
                ...(saved ? {} : { body: { paper_id: paper.id } }),
              },
            );
            status.reload();
          })
        }
      >
        {saved ? <Check size={18} /> : <Bookmark size={18} />}
        {action.pending
          ? "Updating…"
          : saved
            ? "Saved to library"
            : "Save to library"}
      </button>
      <ErrorNotice error={status.error} retry={status.reload} />
      <ErrorNotice error={action.error} />
      {Boolean(historyError) && (
        <p className="field-error" role="status">
          This visit could not be added to your reading history.
        </p>
      )}
    </>
  );
}
function PaperDetail({ paper }: { paper: Paper }) {
  return (
    <>
      <div className="breadcrumb">
        <Link to="/search">Discover</Link>
        <span>/</span>
        <span>Paper details</span>
      </div>
      <div className="detail-layout">
        <article className="paper-detail">
          <div className="tags">
            {paper.categories.map((category) => (
              <Link
                className="tag"
                key={category}
                to={`/search?${new URLSearchParams({ category })}`}
              >
                {category}
              </Link>
            ))}
          </div>
          <h1>{paper.title}</h1>
          <p className="detail-authors">{paper.authors.join(", ")}</p>
          <p className="detail-dates">
            Submitted {dateLabel(paper.submitted_at)} · Updated{" "}
            {dateLabel(paper.updated_at)}
          </p>
          <div className="abstract">
            <p className="eyebrow">Abstract</p>
            <p>{paper.abstract}</p>
          </div>
          <Discussion paperId={paper.id} />
        </article>
        <aside className="paper-aside">
          <p className="eyebrow">Read. Reflect. Revisit.</p>
          <h2>Take a closer look.</h2>
          <p>The full paper is available on arXiv.</p>
          <a
            className="button primary full-width"
            href={paper.pdf_url || paper.abstract_url}
            target="_blank"
            rel="noreferrer"
          >
            <FileText size={18} />
            {paper.pdf_url ? "Read full paper" : "Open on arXiv"}
          </a>
          <PersonalPaperActions paper={paper} />
          <a
            className="text-button"
            href={paper.abstract_url}
            target="_blank"
            rel="noreferrer"
          >
            arXiv abstract page
            <ExternalLink size={14} />
          </a>
          <hr />
          <dl>
            <dt>arXiv identifier</dt>
            <dd>{paper.id}</dd>
            <dt>Primary category</dt>
            <dd>{paper.categories[0] || "Uncategorized"}</dd>
          </dl>
          <p className="helper">
            Research shared openly.
            <br />
            Ideas that travel further.
          </p>
        </aside>
      </div>
    </>
  );
}
export function PaperPage() {
  const [params] = useSearchParams();
  const id = params.get("id");
  const resource = useResource<Paper>(
    id ? `/papers?${new URLSearchParams({ id })}` : null,
  );
  if (!id)
    return (
      <Empty title="Which paper are you looking for?">
        <p>Choose a paper from search to view its details.</p>
        <Link className="button primary" to="/search">
          Explore papers
        </Link>
      </Empty>
    );
  return (
    <>
      {resource.loading && <Loading label="Opening this paper…" />}
      <ErrorNotice error={resource.error} retry={resource.reload} />
      {resource.data && (
        <PaperDetail key={resource.data.id} paper={resource.data} />
      )}
    </>
  );
}
