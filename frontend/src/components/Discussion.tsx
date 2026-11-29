import { useState, type FormEvent } from "react";
import { Link, useLocation } from "react-router-dom";
import { MessageSquare } from "lucide-react";
import { useAuth } from "../auth/AuthProvider";
import { refreshInteractions } from "../api/events";
import { api } from "../api/client";
import { useAction, useResource } from "../api/hooks";
import type { Collection, Comment } from "../types";
import {
  ConfirmDialog,
  Empty,
  ErrorNotice,
  Loading,
  Pagination,
  dateLabel,
} from "./ui";

function CommentForm({
  paperId,
  parentId,
  done,
}: {
  paperId: string;
  parentId?: number;
  done: () => void;
}) {
  const [body, setBody] = useState("");
  const action = useAction();
  async function submit(event: FormEvent) {
    event.preventDefault();
    await action.run(async () => {
      await api("/comments", {
        method: "POST",
        authenticated: true,
        body: {
          paper_id: paperId,
          body: body.trim(),
          ...(parentId ? { parent_id: parentId } : {}),
        },
      });
      refreshInteractions();
      setBody("");
      done();
    });
  }
  return (
    <form className="comment-form" onSubmit={submit}>
      <label>
        {parentId ? "Your reply" : "Join the discussion"}
        <textarea
          value={body}
          onChange={(event) => setBody(event.target.value)}
          maxLength={2000}
          required
          placeholder="Share a thought, ask a question, or add context…"
          rows={3}
        />
      </label>
      <div className="comment-form-footer">
        <span>{body.length.toLocaleString()} / 2,000</span>
        <button
          className="button primary"
          disabled={action.pending || !body.trim()}
        >
          {action.pending
            ? "Posting…"
            : parentId
              ? "Post reply"
              : "Post comment"}
        </button>
      </div>
      <ErrorNotice error={action.error} />
    </form>
  );
}
function CommentItem({
  comment,
  refresh,
}: {
  comment: Comment;
  refresh: () => void;
}) {
  const { user } = useAuth();
  const [expanded, setExpanded] = useState(false);
  const [editing, setEditing] = useState(false);
  const [body, setBody] = useState(comment.body || "");
  const [confirm, setConfirm] = useState(false);
  const action = useAction();
  return (
    <article className="comment">
      <div className="comment-header">
        <span className="avatar">
          {comment.author?.display_name.slice(0, 1).toUpperCase() || "·"}
        </span>
        <div>
          <strong>{comment.author?.display_name || "Deleted comment"}</strong>
          <span>
            {dateLabel(comment.created_at)}
            {comment.updated_at !== comment.created_at && !comment.deleted
              ? " · edited"
              : ""}
          </span>
        </div>
      </div>
      {editing ? (
        <form
          onSubmit={(event) => {
            event.preventDefault();
            void action.run(async () => {
              await api(`/comments/${comment.id}`, {
                method: "PATCH",
                authenticated: true,
                body: { body: body.trim() },
              });
              setEditing(false);
              refresh();
            });
          }}
        >
          <label>
            Edit comment
            <textarea
              maxLength={2000}
              value={body}
              onChange={(event) => setBody(event.target.value)}
              required
              rows={3}
            />
          </label>
          <div className="actions">
            <button
              className="button primary"
              disabled={action.pending || !body.trim()}
            >
              Save
            </button>
            <button
              type="button"
              className="button secondary"
              disabled={action.pending}
              onClick={() => setEditing(false)}
            >
              Cancel
            </button>
          </div>
        </form>
      ) : (
        <p className="comment-body">
          {comment.deleted
            ? "This comment was deleted. Replies are still available below."
            : comment.body}
        </p>
      )}
      <div className="actions comment-actions">
        {comment.parent_id === null &&
          (comment.reply_count > 0 || (user && !comment.deleted)) && (
            <button
              className="text-button"
              aria-expanded={expanded}
              onClick={() => setExpanded(!expanded)}
            >
              <MessageSquare size={15} />
              {expanded
                ? "Hide replies"
                : comment.reply_count === 0
                  ? "Reply"
                  : `${comment.reply_count} ${comment.reply_count === 1 ? "reply" : "replies"}`}
            </button>
          )}
        {comment.can_edit && !editing && (
          <>
            <button
              className="text-button"
              disabled={action.pending}
              onClick={() => {
                setBody(comment.body || "");
                setEditing(true);
              }}
            >
              Edit
            </button>
            <button
              className="text-button danger-text"
              disabled={action.pending}
              onClick={() => setConfirm(true)}
            >
              Delete
            </button>
          </>
        )}
      </div>
      <ErrorNotice error={action.error} />
      {expanded && (
        <div className="replies">
          <CommentList
            paperId={comment.paper_id}
            parentId={comment.id}
            allowPost={!comment.deleted}
            onChanged={refresh}
          />
        </div>
      )}
      {confirm && (
        <ConfirmDialog
          title="Delete your comment?"
          pending={action.pending}
          onCancel={() => setConfirm(false)}
          onConfirm={() =>
            void action.run(async () => {
              await api(`/comments/${comment.id}`, {
                method: "DELETE",
                authenticated: true,
              });
              refreshInteractions();
              setConfirm(false);
              refresh();
            })
          }
        >
          Your comment will be removed. Existing replies will remain readable.
          {Boolean(action.error) && (
            <span className="field-error">
              Could not delete this comment. Please try again.
            </span>
          )}
        </ConfirmDialog>
      )}
    </article>
  );
}
function CommentList({
  paperId,
  parentId,
  allowPost = true,
  onChanged,
}: {
  paperId: string;
  parentId?: number;
  allowPost?: boolean;
  onChanged?: () => void;
}) {
  const { user } = useAuth();
  const [page, setPage] = useState(1);
  const params = new URLSearchParams({ paper_id: paperId, page: String(page) });
  if (parentId) params.set("parent_id", String(parentId));
  const resource = useResource<Collection<Comment>>(`/comments?${params}`, false, true);
  function refresh() {
    resource.reload();
    onChanged?.();
  }
  return (
    <>
      {user && allowPost && (
        <CommentForm paperId={paperId} parentId={parentId} done={refresh} />
      )}
      <ErrorNotice error={resource.error} retry={resource.reload} />
      {resource.loading && <Loading label="Loading discussion…" />}
      {resource.data?.items.map((comment) => (
        <CommentItem key={comment.id} comment={comment} refresh={refresh} />
      ))}
      {resource.data && !resource.data.items.length && !parentId && (
        <Empty title="An idea worth discussing">
          <p>Be the first to share a perspective on this paper.</p>
        </Empty>
      )}
      {resource.data && (
        <Pagination
          page={page}
          hasNext={resource.data.has_next}
          onChange={setPage}
        />
      )}
    </>
  );
}
export function Discussion({ paperId }: { paperId: string }) {
  const { user } = useAuth();
  const location = useLocation();
  return (
    <section className="discussion">
      <div className="section-heading">
        <h2>Discussion</h2>
        <MessageSquare size={22} />
      </div>
      {!user && (
        <p className="info-notice">
          <Link
            to={`/sign-in?${new URLSearchParams({ next: location.pathname + location.search })}`}
          >
            Sign in
          </Link>{" "}
          to share your thoughts and reply to other researchers.
        </p>
      )}
      <CommentList paperId={paperId} />
    </section>
  );
}
