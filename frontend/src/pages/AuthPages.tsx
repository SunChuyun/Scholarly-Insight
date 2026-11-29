import { useState, type FormEvent } from "react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router-dom";
import {
  createUserWithEmailAndPassword,
  sendPasswordResetEmail,
  signInWithEmailAndPassword,
  signOut,
} from "firebase/auth";
import { auth } from "../auth/firebase";
import { useAuth } from "../auth/AuthProvider";
import { api } from "../api/client";
import { useAction, useResource } from "../api/hooks";
import { ErrorNotice, Loading, PageHeading } from "../components/ui";
import type { Profile } from "../types";

export function safeReturnPath(value: string | null) {
  return value?.startsWith("/") &&
    !value.startsWith("//") &&
    !value.includes("\\") &&
    !value.startsWith("/sign-in")
    ? value
    : "/library";
}
export function SignInPage() {
  const { user } = useAuth();
  const [params] = useSearchParams();
  const next = safeReturnPath(params.get("next"));
  const [mode, setMode] = useState<"sign-in" | "register" | "reset">("sign-in");
  const [success, setSuccess] = useState(false);
  const action = useAction();
  const navigate = useNavigate();
  if (user && params.get("reauth") !== "true")
    return <Navigate to={next} replace />;
  const title =
    mode === "register"
      ? "Make room for discovery."
      : mode === "reset"
        ? "Reset your password."
        : "Welcome back, curious mind.";
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!auth) return;
    const values = new FormData(event.currentTarget);
    const email = String(values.get("email")).trim();
    const password = String(values.get("password"));
    void action.run(async () => {
      if (mode === "reset") {
        await sendPasswordResetEmail(auth!, email);
        setSuccess(true);
        return;
      }
      if (mode === "register")
        await createUserWithEmailAndPassword(auth!, email, password);
      else await signInWithEmailAndPassword(auth!, email, password);
      navigate(next, { replace: true });
    });
  }
  return (
    <section className="auth-layout">
      <div className="auth-story">
        <p className="eyebrow">Scholarly Insight</p>
        <h1>
          Your next idea <br />
          is out there.
        </h1>
        <p>
          Build a library of possibilities.
          <br />
          Follow the questions that matter to you.
        </p>
        <div className="orbit-art" aria-hidden="true">
          <span />
          <span />
          <span />
          <b>si</b>
        </div>
      </div>
      <div className="auth-panel">
        <p className="eyebrow">Your research workspace</p>
        <h2>{title}</h2>
        <p className="muted">
          {mode === "register"
            ? "Create an account to save, follow, and discuss research."
            : mode === "reset"
              ? "We will send you a link to choose a new password."
              : "Sign in to pick up where you left off."}
        </p>
        {!auth && (
          <div className="info-notice">
            Account access is not configured yet. You can still{" "}
            <Link to="/search">explore papers</Link>.
          </div>
        )}
        {success ? (
          <div className="success-notice" role="status">
            If an account matches this address, a reset link will be sent. Check
            your inbox.
          </div>
        ) : (
          <form onSubmit={submit}>
            <fieldset disabled={!auth || action.pending}>
              <label>
                Email address
                <input
                  name="email"
                  type="email"
                  autoComplete="email"
                  placeholder="you@university.edu"
                  required
                />
              </label>
              {mode !== "reset" && (
                <label>
                  Password
                  <input
                    name="password"
                    type="password"
                    autoComplete={
                      mode === "register" ? "new-password" : "current-password"
                    }
                    minLength={mode === "register" ? 6 : undefined}
                    required
                    placeholder={
                      mode === "register"
                        ? "At least 6 characters"
                        : "Enter your password"
                    }
                  />
                </label>
              )}
              <ErrorNotice error={action.error} />
              <button className="button primary full-width">
                {action.pending
                  ? "Please wait…"
                  : mode === "register"
                    ? "Create account"
                    : mode === "reset"
                      ? "Send reset link"
                      : "Sign in"}
              </button>
            </fieldset>
          </form>
        )}
        <div className="auth-links">
          <button
            className="text-button"
            disabled={action.pending}
            onClick={() => {
              setMode(mode === "sign-in" ? "register" : "sign-in");
              action.clearError();
              setSuccess(false);
            }}
          >
            {mode === "sign-in"
              ? "New here? Create an account"
              : "Already have an account? Sign in"}
          </button>
          {mode === "sign-in" && (
            <button
              className="text-button"
              onClick={() => {
                setMode("reset");
                action.clearError();
              }}
            >
              Forgot password?
            </button>
          )}
        </div>
        <Link to="/search" className="guest-link">
          Continue exploring without an account
        </Link>
      </div>
    </section>
  );
}
export function AccountPage() {
  const profile = useResource<Profile>("/me", true);
  const action = useAction();
  const navigate = useNavigate();
  const [saved, setSaved] = useState(false);
  function update(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const display_name = String(
      new FormData(event.currentTarget).get("display_name"),
    ).trim();
    setSaved(false);
    void action.run(async () => {
      await api("/me", {
        method: "PATCH",
        authenticated: true,
        body: { display_name },
      });
      setSaved(true);
      profile.reload();
    });
  }
  return (
    <>
      <PageHeading
        eyebrow="Your workspace"
        title="Account"
        description="A little about the person behind the research."
      />
      {profile.loading && <Loading />}
      <ErrorNotice error={profile.error} retry={profile.reload} />
      {profile.data && (
        <section className="panel account-panel">
          <div className="avatar large">
            {profile.data.display_name.slice(0, 1).toUpperCase() || "R"}
          </div>
          <form onSubmit={update}>
            <label>
              Display name
              <input
                key={profile.data.display_name}
                name="display_name"
                defaultValue={profile.data.display_name}
                maxLength={80}
                required
                onChange={() => setSaved(false)}
              />
            </label>
            <label>
              Email address
              <input readOnly value={profile.data.email || ""} />
            </label>
            <p className="muted">
              Your display name appears next to your comments.
            </p>
            <ErrorNotice error={action.error} />
            {saved && (
              <p className="success-text" role="status">
                Your profile has been updated.
              </p>
            )}
            <div className="actions">
              <button className="button primary" disabled={action.pending}>
                Save changes
              </button>
              <button
                type="button"
                className="button secondary"
                disabled={action.pending}
                onClick={() =>
                  void action.run(async () => {
                    if (auth) await signOut(auth);
                    navigate("/search");
                  })
                }
              >
                Sign out
              </button>
            </div>
          </form>
        </section>
      )}
    </>
  );
}
