import { useEffect, type ReactNode } from "react";
import {
  Link,
  NavLink,
  Navigate,
  Route,
  Routes,
  useLocation,
} from "react-router-dom";
import {
  Bell,
  Bookmark,
  BookOpen,
  Compass,
  Radio,
  UserRound,
} from "lucide-react";
import { useAuth } from "./auth/AuthProvider";
import { useResource } from "./api/hooks";
import type { Inbox } from "./types";
import { Empty, Loading } from "./components/ui";
import { SearchPage } from "./pages/SearchPage";
import { PaperPage } from "./pages/PaperPage";
import { AccountPage, SignInPage } from "./pages/AuthPages";
import {
  LibraryPage,
  NotificationsPage,
  SubscriptionsPage,
} from "./pages/WorkspacePages";

function Protected({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  const location = useLocation();
  if (!user)
    return (
      <Navigate
        replace
        to={`/sign-in?${new URLSearchParams({ next: location.pathname + location.search })}`}
      />
    );
  return children;
}
function Workspace() {
  const { user } = useAuth();
  const location = useLocation();
  const inbox = useResource<Inbox>(
    user ? "/notifications?limit=1" : null,
    true,
  );
  useEffect(() => {
    if (!user) return;
    const refresh = () => inbox.reload();
    const timer = window.setInterval(() => {
      if (document.visibilityState === "visible") refresh();
    }, 60000);
    window.addEventListener("focus", refresh);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener("focus", refresh);
    };
  }, [user]);
  useEffect(() => {
    const name =
      (
        {
          "/search": "Discover",
          "/paper": "Paper details",
          "/library": "Library",
          "/subscriptions": "Subscriptions",
          "/notifications": "Notifications",
          "/account": "Account",
          "/sign-in": "Sign in",
        } as Record<string, string>
      )[location.pathname] || "Discover";
    document.title = `${name} · Scholarly Insight`;
    window.scrollTo(0, 0);
  }, [location.pathname]);
  const links = [
    { to: "/search", label: "Discover", Icon: Compass },
    { to: "/library", label: "My library", Icon: Bookmark },
    { to: "/subscriptions", label: "Subscriptions", Icon: Radio },
  ];
  return (
    <div className="app-shell">
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      <header className="site-header">
        <div className="header-inner">
          <Link
            className="brand"
            to="/search"
            aria-label="Scholarly Insight home"
          >
            <span className="brand-mark">
              <BookOpen size={24} strokeWidth={1.6} />
            </span>
            <span>
              scholarly<span className="brand-light"> insight</span>
            </span>
          </Link>
          <nav className="main-nav" aria-label="Main navigation">
            {links.map(({ to, label, Icon }) => (
              <NavLink key={to} to={to}>
                <Icon size={17} />
                {label}
              </NavLink>
            ))}
          </nav>
          <div className="header-account">
            {user ? (
              <>
                <NavLink
                  className="notification-link icon-button"
                  to="/notifications"
                  aria-label={`Notifications${inbox.data ? `, ${inbox.data.unread_count} unread` : ""}`}
                >
                  <Bell size={20} />
                  {Boolean(inbox.data?.unread_count) && (
                    <span className="notification-badge">
                      {inbox.data!.unread_count > 99
                        ? "99+"
                        : inbox.data!.unread_count}
                    </span>
                  )}
                </NavLink>
                <NavLink
                  className="account-link"
                  to="/account"
                  aria-label="Your account"
                >
                  <UserRound size={19} />
                </NavLink>
              </>
            ) : (
              <Link className="button small secondary" to="/sign-in">
                Sign in
              </Link>
            )}
          </div>
        </div>
      </header>
      <main id="main" className="main-content">
        <Routes>
          <Route path="/" element={<Navigate to="/search" replace />} />
          <Route path="/search" element={<SearchPage />} />
          <Route path="/paper" element={<PaperPage />} />
          <Route path="/sign-in" element={<SignInPage />} />
          <Route
            path="/account"
            element={
              <Protected>
                <AccountPage />
              </Protected>
            }
          />
          <Route
            path="/library"
            element={
              <Protected>
                <LibraryPage />
              </Protected>
            }
          />
          <Route
            path="/subscriptions"
            element={
              <Protected>
                <SubscriptionsPage />
              </Protected>
            }
          />
          <Route
            path="/notifications"
            element={
              <Protected>
                <NotificationsPage refreshCount={inbox.reload} />
              </Protected>
            }
          />
          <Route
            path="*"
            element={
              <Empty title="This page is still undiscovered">
                <p>Let's get you back to the research.</p>
                <Link className="button primary" to="/search">
                  Explore papers
                </Link>
              </Empty>
            }
          />
        </Routes>
      </main>
      <footer className="site-footer">
        <Link className="footer-brand" to="/search">
          <BookOpen size={17} />
          Scholarly Insight
        </Link>
        <span>
          Built for curiosity. Powered by{" "}
          <a href="https://arxiv.org" target="_blank" rel="noreferrer">
            arXiv
          </a>
          .
        </span>
        <span>Open research. New perspectives.</span>
      </footer>
    </div>
  );
}
export default function App() {
  const { user, loading } = useAuth();
  // Remount every user-scoped resource on identity change; never retain another user's data.
  return loading ? (
    <Loading label="Opening your workspace…" />
  ) : (
    <Workspace key={user?.uid || "guest"} />
  );
}
