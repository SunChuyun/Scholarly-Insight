import { useEffect, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { Bookmark, MessageSquare, ThumbsUp } from "lucide-react";
import { useAuth } from "../auth/AuthProvider";
import { api } from "../api/client";
import { useAction, useResource } from "../api/hooks";
import { Discussion } from "./Discussion";
import { ErrorNotice } from "./ui";

import { refreshInteractions } from "../api/events";
type Engagement = { likes: number; favorites: number; comments: number; liked: boolean; saved: boolean };

export function PaperInteractions({ paperId, initiallyOpen = false }: { paperId: string; initiallyOpen?: boolean }) {
  const { user } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const [open, setOpen] = useState(initiallyOpen);
  const stats = useResource<Engagement>(`/engagement?${new URLSearchParams({ paper_id: paperId })}`, false, true);
  const action = useAction();
  useEffect(() => {
    const refresh = () => stats.reload();
    const timer = window.setInterval(() => {
      if (document.visibilityState === "visible") refresh();
    }, 60000);
    window.addEventListener("paper-interactions-changed", refresh);
    window.addEventListener("focus", refresh);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener("paper-interactions-changed", refresh);
      window.removeEventListener("focus", refresh);
    };
  }, [paperId]);
  function toggle(kind: "likes" | "favorites", active: boolean) {
    if (!user) {
      navigate(`/sign-in?${new URLSearchParams({ next: location.pathname + location.search })}`);
      return;
    }
    void action.run(async () => {
      await api(active ? `/${kind}?${new URLSearchParams({ paper_id: paperId })}` : `/${kind}`, {
        method: active ? "DELETE" : "PUT", authenticated: true,
        ...(active ? {} : { body: { paper_id: paperId } }),
      });
      refreshInteractions();
    });
  }
  const data = stats.data;
  return <div className="paper-interactions">
    <div className="interaction-bar" aria-label="Paper interactions">
      <button className={`interaction-button ${data?.liked ? "selected" : ""}`} aria-pressed={Boolean(data?.liked)} disabled={action.pending || (Boolean(user) && !data)} onClick={() => toggle("likes", Boolean(data?.liked))}>
        <ThumbsUp size={18} /> {data?.liked ? "Liked" : "Like"} <span>{data?.likes ?? "—"}</span>
      </button>
      <button className={`interaction-button ${data?.saved ? "selected" : ""}`} aria-label={data?.saved ? "Saved to library" : "Save to library"} aria-pressed={Boolean(data?.saved)} disabled={action.pending || (Boolean(user) && !data)} onClick={() => toggle("favorites", Boolean(data?.saved))}>
        <Bookmark size={18} /> {data?.saved ? "Saved" : "Save"} <span>{data?.favorites ?? "—"}</span>
      </button>
      <button className={`interaction-button ${open ? "selected" : ""}`} aria-expanded={open} onClick={() => setOpen(!open)}>
        <MessageSquare size={18} /> Comments <span>{data?.comments ?? "—"}</span>
      </button>
    </div>
    <ErrorNotice error={stats.error} retry={stats.reload} />
    <ErrorNotice error={action.error} />
    {open && <Discussion paperId={paperId} />}
  </div>;
}
