import { beforeEach, describe, expect, it, vi } from "vitest";
const { mockAuth } = vi.hoisted(() => ({
  mockAuth: {
    currentUser: null as null | {
      uid: string;
      getIdToken: ReturnType<typeof vi.fn>;
    },
  },
}));
vi.mock("../auth/firebase", () => ({ auth: mockAuth }));
import { api, retryTimestamp } from "../api/client";

const json = (body: unknown, status = 200, headers = {}) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json", ...headers },
  });
beforeEach(() => {
  mockAuth.currentUser = null;
});
describe("HTTP integration contracts", () => {
  it("accepts empty 204 responses from deletes", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(new Response(null, { status: 204 })),
    );
    await expect(
      api("/history", { method: "DELETE" }),
    ).resolves.toBeUndefined();
  });
  it("reports an HTML proxy error as a transport failure", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response("<h1>Bad Gateway</h1>", {
          status: 502,
          headers: { "Content-Type": "text/html" },
        }),
      ),
    );
    await expect(api("/search?q=test")).rejects.toMatchObject({
      code: "TRANSPORT_ERROR",
      status: 502,
    });
  });
  it("retains server errors and Retry-After deadlines", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        json({ error: { code: "SEARCH_BUSY", message: "Try later." } }, 503, {
          "Retry-After": "30",
        }),
      ),
    );
    const before = Date.now();
    try {
      await api("/search?q=test");
      throw new Error("Expected failure");
    } catch (error) {
      expect(error).toMatchObject({
        code: "SEARCH_BUSY",
        message: "Try later.",
        status: 503,
      });
      expect((error as { retryAt: number }).retryAt).toBeGreaterThanOrEqual(
        before + 30000,
      );
    }
    expect(retryTimestamp("Wed, 01 Jan 2031 00:00:00 GMT")).toBe(
      Date.parse("2031-01-01T00:00:00Z"),
    );
  });
  it("refreshes a rejected token once for reads", async () => {
    const getIdToken = vi
      .fn()
      .mockResolvedValueOnce("old")
      .mockResolvedValueOnce("fresh");
    mockAuth.currentUser = { uid: "reader", getIdToken };
    const requests: string[] = [];
    const fetch = vi
      .fn()
      .mockImplementation(async (_: string, options: RequestInit) => {
        requests.push(new Headers(options.headers).get("Authorization")!);
        return requests.length === 1
          ? json({ error: {} }, 401)
          : json({ items: [] });
      });
    vi.stubGlobal("fetch", fetch);
    await expect(api("/favorites", { authenticated: true })).resolves.toEqual({
      items: [],
    });
    expect(requests).toEqual(["Bearer old", "Bearer fresh"]);
    expect(getIdToken).toHaveBeenLastCalledWith(true);
  });
  it("never automatically replays a mutation", async () => {
    mockAuth.currentUser = {
      uid: "reader",
      getIdToken: vi.fn().mockResolvedValue("token"),
    };
    const fetch = vi
      .fn()
      .mockResolvedValue(json({ error: { message: "Sign in again." } }, 401));
    vi.stubGlobal("fetch", fetch);
    await expect(
      api("/comments", {
        method: "POST",
        authenticated: true,
        body: { body: "Hello" },
      }),
    ).rejects.toMatchObject({ status: 401 });
    expect(fetch).toHaveBeenCalledTimes(1);
  });
  it("does not send unauthenticated private requests", async () => {
    const fetch = vi.fn();
    vi.stubGlobal("fetch", fetch);
    await expect(api("/me", { authenticated: true })).rejects.toMatchObject({
      status: 401,
    });
    expect(fetch).not.toHaveBeenCalled();
  });
});
