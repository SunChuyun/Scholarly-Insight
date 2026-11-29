import { useEffect, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Bell, Plus, Radio, Trash2 } from "lucide-react";
import { refreshInteractions } from "../api/events";
import { api } from "../api/client";
import { useAction, useResource } from "../api/hooks";
import type { Activity, Collection, Inbox, Subscription } from "../types";
import { PaperCard } from "../components/PaperCard";
import {
  ConfirmDialog,
  Empty,
  ErrorNotice,
  Loading,
  PageHeading,
  Pagination,
  dateLabel,
} from "../components/ui";

function pageNumber(params: URLSearchParams) {
  const page = Number(params.get("page") || 1);
  return Number.isInteger(page) && page > 0 && page <= 1000 ? page : 1;
}
export function LibraryPage() {
  const [params, setParams] = useSearchParams();
  const tab = params.get("tab") === "history" ? "history" : "favorites";
  const page = pageNumber(params);
  const resource = useResource<Collection<Activity>>(
    `/${tab}?page=${page}`,
    true,
  );
  const action = useAction();
  const [confirm, setConfirm] = useState(false);
  function setPage(value: number) {
    setParams({ tab, page: String(value) });
  }
  useEffect(() => {
    if (resource.data?.items.length === 0 && page > 1)
      setParams({ tab, page: String(page - 1) }, { replace: true });
  }, [resource.data, page, tab, setParams]);
  return (
    <>
      <PageHeading
        eyebrow="Your workspace"
        title="Your library"
        description="Good ideas deserve a place to come back to."
      />
      <div className="toolbar">
        <div className="tabs" aria-label="Library sections">
          <Link
            className={tab === "favorites" ? "active" : ""}
            to="/library?tab=favorites"
            aria-current={tab === "favorites" ? "page" : undefined}
          >
            Favorites
          </Link>
          <Link
            className={tab === "history" ? "active" : ""}
            to="/library?tab=history"
            aria-current={tab === "history" ? "page" : undefined}
          >
            Reading history
          </Link>
        </div>
        {tab === "history" && Boolean(resource.data?.items.length) && (
          <button
            className="text-button danger-text"
            disabled={action.pending}
            onClick={() => setConfirm(true)}
          >
            <Trash2 size={16} />
            Clear history
          </button>
        )}
      </div>
      <ErrorNotice error={action.error} />
      <ErrorNotice error={resource.error} retry={resource.reload} />
      {resource.loading && <Loading />}
      {resource.data &&
        (resource.data.items.length ? (
          <div className="paper-list">
            {resource.data.items.map((item) => (
              <PaperCard
                key={item.paper_id}
                paper={item.paper}
                note={`${tab === "favorites" ? "Saved" : "Read"} ${dateLabel(item.saved_at || item.viewed_at!)}`}
              >
                <button
                  className="text-button"
                  disabled={action.pending}
                  onClick={() =>
                    void action.run(async () => {
                      await api(
                        `/${tab}?${new URLSearchParams({ paper_id: item.paper_id })}`,
                        { method: "DELETE", authenticated: true },
                      );
                      refreshInteractions();
                      resource.reload();
                    })
                  }
                >
                  Remove
                </button>
              </PaperCard>
            ))}
          </div>
        ) : (
          <Empty
            title={
              tab === "favorites"
                ? "Your next favorite is waiting"
                : "A fresh reading list"
            }
          >
            <p>
              {tab === "favorites"
                ? "Save a paper from its detail page to keep it here."
                : "Papers you open while signed in will appear here."}
            </p>
            <Link to="/search" className="button primary">
              Explore papers
            </Link>
          </Empty>
        ))}
      {resource.data && (
        <Pagination
          page={page}
          hasNext={resource.data.has_next}
          onChange={setPage}
        />
      )}
      {confirm && (
        <ConfirmDialog
          title="Clear your reading history?"
          pending={action.pending}
          onCancel={() => setConfirm(false)}
          onConfirm={() =>
            void action.run(async () => {
              await api("/history/all", {
                method: "DELETE",
                authenticated: true,
              });
              setConfirm(false);
              resource.reload();
            })
          }
        >
          This removes all papers from your reading history. Your favorites will
          stay in your library.
          {Boolean(action.error) && (
            <span className="field-error">
              Could not clear history. Cancel and review the error, or try
              again.
            </span>
          )}
        </ConfirmDialog>
      )}
    </>
  );
}
export function SubscriptionsPage() {
  const resource = useResource<{ items: Subscription[] }>(
    "/subscriptions",
    true,
  );
  const action = useAction();
  const [validation, setValidation] = useState("");
  const [remove, setRemove] = useState<Subscription | null>(null);
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const values = new FormData(form);
    const query = String(values.get("query") || "").trim();
    const category = String(values.get("category") || "").trim();
    if (!query && !category) {
      setValidation("Add a keyword, a category, or both.");
      return;
    }
    setValidation("");
    void action.run(async () => {
      await api("/subscriptions", {
        method: "POST",
        authenticated: true,
        body: { query, category },
      });
      form.reset();
      resource.reload();
    });
  }
  return (
    <>
      <PageHeading
        eyebrow="Keep your curiosity going"
        title="Your subscriptions"
        description="Stay up to date with new papers in the topics you care about."
      />
      <section className="panel subscription-form">
        <div>
          <span className="empty-icon">
            <Radio size={24} />
          </span>
          <h2>What are you exploring?</h2>
          <p>Follow a keyword, an arXiv category, or a combination of both.</p>
        </div>
        <form onSubmit={submit}>
          <div className="form-row">
            <label>
              Keywords
              <input
                name="query"
                maxLength={160}
                placeholder="e.g. large language models"
              />
            </label>
            <label>
              arXiv category
              <input name="category" maxLength={40} placeholder="e.g. cs.CL" />
            </label>
            <button
              className="button primary"
              disabled={
                action.pending ||
                !resource.data ||
                resource.data.items.length >= 20
              }
            >
              <Plus size={17} />
              Follow topic
            </button>
          </div>
          {validation && (
            <p className="field-error" role="alert">
              {validation}
            </p>
          )}
        </form>
        <p className="helper">
          Checked daily. Your first check establishes a starting point; alerts
          arrive for new papers found in later checks.
        </p>
      </section>
      <div className="section-heading">
        <h2>Your topics</h2>
        <span>
          {resource.data
            ? `${resource.data.items.length} of 20 subscriptions`
            : "Up to 20 subscriptions"}
        </span>
      </div>
      <ErrorNotice error={action.error} />
      <ErrorNotice error={resource.error} retry={resource.reload} />
      {resource.loading && <Loading />}
      {resource.data &&
        (resource.data.items.length ? (
          <div className="subscription-list">
            {resource.data.items.map((item) => (
              <article className="subscription-card" key={item.id}>
                <div className="subscription-title">
                  <Radio size={22} />
                  <div>
                    <h3>{item.query || item.category}</h3>
                    <p>
                      {item.category && item.query
                        ? item.category
                        : "Research updates"}{" "}
                      · {item.enabled ? "Following" : "Paused"}
                    </p>
                  </div>
                </div>
                <div className="actions">
                  <button
                    className="button secondary"
                    disabled={action.pending}
                    onClick={() =>
                      void action.run(async () => {
                        await api(`/subscriptions/${item.id}`, {
                          method: "PATCH",
                          authenticated: true,
                          body: { enabled: !item.enabled },
                        });
                        refreshInteractions();
                      resource.reload();
                      })
                    }
                  >
                    {item.enabled ? "Pause" : "Resume"}
                  </button>
                  <button
                    className="icon-button"
                    aria-label={`Remove subscription ${item.query || item.category}`}
                    disabled={action.pending}
                    onClick={() => setRemove(item)}
                  >
                    <Trash2 size={18} />
                  </button>
                </div>
              </article>
            ))}
          </div>
        ) : (
          <Empty title="Follow your first idea">
            <p>Add a topic above and let new research come to you.</p>
          </Empty>
        ))}
      {remove && (
        <ConfirmDialog
          title="Remove this subscription?"
          pending={action.pending}
          onCancel={() => setRemove(null)}
          onConfirm={() =>
            void action.run(async () => {
              await api(`/subscriptions/${remove.id}`, {
                method: "DELETE",
                authenticated: true,
              });
              setRemove(null);
              resource.reload();
            })
          }
        >
          You will stop receiving updates for {remove.query || remove.category}.
          Existing notifications will remain.
          {Boolean(action.error) && (
            <span className="field-error">
              Could not remove this topic. Please try again.
            </span>
          )}
        </ConfirmDialog>
      )}
    </>
  );
}
export function NotificationsPage({
  refreshCount,
}: {
  refreshCount: () => void;
}) {
  const [params, setParams] = useSearchParams();
  const unread = params.get("unread") === "true";
  const page = pageNumber(params);
  const resource = useResource<Inbox>(
    `/notifications?page=${page}&unread=${unread}`,
    true,
  );
  const action = useAction();
  useEffect(() => {
    if (resource.data?.items.length === 0 && page > 1)
      setParams(
        { unread: String(unread), page: String(page - 1) },
        { replace: true },
      );
  }, [resource.data, page, unread, setParams]);
  function mark(path: string, read: boolean) {
    void action.run(async () => {
      await api(path, { method: "PATCH", authenticated: true, body: { read } });
      resource.reload();
      refreshCount();
    });
  }
  return (
    <>
      <PageHeading
        eyebrow="From your research community"
        title="Notifications"
        description="New papers from the topics you follow, all in one place."
      >
        <span className="count-pill">
          <Bell size={16} />
          {resource.data?.unread_count ?? "—"} unread
        </span>
      </PageHeading>
      <div className="toolbar">
        <div className="tabs">
          <Link
            className={!unread ? "active" : ""}
            to="/notifications"
            aria-current={!unread ? "page" : undefined}
          >
            All updates
          </Link>
          <Link
            className={unread ? "active" : ""}
            to="/notifications?unread=true"
            aria-current={unread ? "page" : undefined}
          >
            Unread
          </Link>
        </div>
        <button
          className="text-button"
          disabled={action.pending || !resource.data?.unread_count}
          onClick={() => mark("/notifications", true)}
        >
          Mark all as read
        </button>
      </div>
      <ErrorNotice error={action.error} />
      <ErrorNotice error={resource.error} retry={resource.reload} />
      {resource.loading && <Loading />}
      {resource.data &&
        (resource.data.items.length ? (
          <div className="paper-list">
            {resource.data.items.map((item) => (
              <div
                key={item.id}
                className={
                  item.read_at ? "notification read" : "notification unread"
                }
              >
                <PaperCard
                  paper={item.paper}
                  note={`${item.read_at ? "Read" : "New paper"} · ${dateLabel(item.created_at)}`}
                >
                  <button
                    className="text-button"
                    disabled={action.pending}
                    onClick={() =>
                      mark(`/notifications/${item.id}`, Boolean(!item.read_at))
                    }
                  >
                    Mark as {item.read_at ? "unread" : "read"}
                  </button>
                </PaperCard>
              </div>
            ))}
          </div>
        ) : (
          <Empty
            title={
              unread
                ? "You're all caught up"
                : "Good research takes a little time"
            }
          >
            <p>
              {unread
                ? "New unread updates will appear here."
                : "Follow a topic to receive new papers after the first baseline check."}
            </p>
            <Link className="button secondary" to="/subscriptions">
              Manage subscriptions
            </Link>
          </Empty>
        ))}
      {resource.data && (
        <Pagination
          page={page}
          hasNext={resource.data.has_next}
          onChange={(value) =>
            setParams({ unread: String(unread), page: String(value) })
          }
        />
      )}
    </>
  );
}
