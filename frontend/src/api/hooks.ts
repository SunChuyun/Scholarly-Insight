import { useEffect, useRef, useState } from "react";
import { api } from "./client";

export function useResource<T>(path: string | null, authenticated = false) {
  const [revision, setRevision] = useState(0);
  const [state, setState] = useState<{
    key: string | null;
    revision: number;
    data?: T;
    error?: unknown;
    loading: boolean;
  }>({ key: path, revision, loading: Boolean(path) });
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    setState({ key: path, revision, loading: true });
    api<T>(path, { authenticated, signal: controller.signal }).then(
      (data) => {
        if (!controller.signal.aborted)
          setState({ key: path, revision, data, loading: false });
      },
      (error) => {
        if (!controller.signal.aborted)
          setState({ key: path, revision, error, loading: false });
      },
    );
    return () => controller.abort();
  }, [path, authenticated, revision]);
  const current =
    path && state.key === path && state.revision === revision
      ? state
      : { loading: Boolean(path), data: undefined, error: undefined };
  return { ...current, reload: () => setRevision((value) => value + 1) };
}

export function useAction() {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<unknown>();
  const busy = useRef(false);
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);
  async function run(task: () => Promise<void>) {
    if (busy.current) return false;
    busy.current = true;
    setPending(true);
    setError(undefined);
    try {
      await task();
      return true;
    } catch (e) {
      if (mounted.current) setError(e);
      return false;
    } finally {
      busy.current = false;
      if (mounted.current) setPending(false);
    }
  }
  return { pending, error, run, clearError: () => setError(undefined) };
}
