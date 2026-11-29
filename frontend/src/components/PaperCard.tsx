import { PaperInteractions } from "./PaperInteractions";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { ExternalLink } from "lucide-react";
import type { Paper } from "../types";
import { dateLabel, paperPath } from "./ui";

export function PaperCard({
  paper,
  children,
  note,
}: {
  paper: Paper;
  children?: ReactNode;
  note?: ReactNode;
}) {
  return (
    <article className="paper-card">
      <div className="paper-meta">
        <div className="tags">
          {paper.categories.slice(0, 3).map((category) => (
            <Link
              key={category}
              to={`/search?${new URLSearchParams({ category })}`}
              className="tag"
            >
              {category}
            </Link>
          ))}
        </div>
        <span>{dateLabel(paper.submitted_at)}</span>
      </div>
      <h2>
        <Link to={paperPath(paper.id)}>{paper.title}</Link>
      </h2>
      <p className="authors">
        {paper.authors.slice(0, 5).join(", ")}
        {paper.authors.length > 5 ? ` +${paper.authors.length - 5} more` : ""}
      </p>
      <p className="abstract-preview">{paper.abstract}</p>
      <div className="paper-footer">
        <span className="paper-note">{note || `arXiv:${paper.id}`}</span>
        <div className="actions">
          {children}
          <a
            className="text-button"
            href={paper.abstract_url}
            target="_blank"
            rel="noreferrer"
          >
            View on arXiv <ExternalLink size={14} />
          </a>
        </div>
      </div>
      <PaperInteractions paperId={paper.id} />
    </article>
  );
}
