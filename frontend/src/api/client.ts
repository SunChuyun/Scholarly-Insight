import { auth } from "../auth/firebase";

export class ApiError extends Error {
  constructor(
    message: string,
    public status = 0,
    public code = "NETWORK_ERROR",
    public retryAt = 0,
  ) {
    super(message);
  }
}
export function retryTimestamp(value: string | null) {
  if (!value) return 0;
  const seconds = Number(value);
  return Number.isFinite(seconds)
    ? Date.now() + Math.max(0, seconds) * 1000
    : Date.parse(value) || 0;
}
type Options = Omit<RequestInit, "body"> & {
  body?: unknown;
  authenticated?: boolean;
};
export async function api<T>(path: string, options: Options = {}): Promise<T> {
  const { body, authenticated = false, ...init } = options;
  const user = auth?.currentUser;
  if (authenticated && !user)
    throw new ApiError("Please sign in to continue.", 401, "SIGN_IN_REQUIRED");
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");
  if (body !== undefined) headers.set("Content-Type", "application/json");
  if (user) headers.set("Authorization", `Bearer ${await user.getIdToken()}`);
  const send = () =>
    fetch(
      `${(import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "")}/api${path}`,
      {
        ...init,
        headers,
        body: body === undefined ? undefined : JSON.stringify(body),
      },
    );
  let response: Response;
  try {
    response = await send();
    // Only replay reads; mutations may have succeeded before an authentication error reached us.
    if (
      response.status === 401 &&
      user &&
      (!init.method || init.method === "GET") &&
      auth?.currentUser?.uid === user.uid
    ) {
      headers.set("Authorization", `Bearer ${await user.getIdToken(true)}`);
      response = await send();
    }
  } catch (error) {
    if (error instanceof Error && error.name === "AbortError") throw error;
    throw new ApiError(
      "Cannot reach the server. Check your connection and try again.",
    );
  }
  if (response.status === 204) return undefined as T;
  const retryAt = retryTimestamp(response.headers.get("Retry-After"));
  if (!response.headers.get("Content-Type")?.includes("application/json")) {
    throw new ApiError(
      "The server returned an unexpected response. Please try again.",
      response.status,
      "TRANSPORT_ERROR",
      retryAt,
    );
  }
  let payload;
  try {
    payload = await response.json();
  } catch {
    throw new ApiError(
      "The server returned invalid data. Please try again.",
      response.status,
      "TRANSPORT_ERROR",
      retryAt,
    );
  }
  if (!response.ok)
    throw new ApiError(
      payload.error?.message || "The request could not be completed.",
      response.status,
      payload.error?.code,
      retryAt,
    );
  return payload as T;
}
