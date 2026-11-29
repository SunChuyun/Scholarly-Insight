import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ExternalLink, FileText } from "lucide-react";
import { useAuth } from "../auth/AuthProvider";
import { api } from "../api/client";
import { useResource } from "../api/hooks";
import type { Paper } from "../types";
import { PaperInteractions } from "../components/PaperInteractions";
import {
  Empty,
  ErrorNotice,
  Loading,
  dateLabel,
} from "../components/ui";

function PersonalPaperActions({ paper }: { paper: Paper }) {
  const { user } = useAuth();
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
  return historyError ? <p className="field-error" role="status">This visit could not be added to your reading history.</p> : null;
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
          <PaperInteractions paperId={paper.id} initiallyOpen />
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
