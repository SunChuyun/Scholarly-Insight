import { beforeEach, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
const state = vi.hoisted(() => ({
  user: {
    uid: "reader-a",
    getIdToken: vi.fn().mockResolvedValue("test-token"),
  } as { uid: string; getIdToken: ReturnType<typeof vi.fn> } | null,
}));
vi.mock("../auth/firebase", () => ({
  auth: {
    get currentUser() {
      return state.user;
    },
  },
}));
vi.mock("../auth/AuthProvider", () => ({
  useAuth: () => ({ user: state.user, loading: false }),
}));
import App from "../App";
import { Discussion } from "../components/Discussion";
import {
  LibraryPage,
  NotificationsPage,
  SubscriptionsPage,
} from "../pages/WorkspacePages";
import { PaperPage } from "../pages/PaperPage";
import { SignInPage } from "../pages/AuthPages";

const paper = {
  id: "1706.03762v7",
  title: "Attention Is All You Need",
  authors: ["Researcher"],
  abstract: "A paper abstract.",
  categories: ["cs.CL"],
  submitted_at: "2017-06-12T00:00:00Z",
  updated_at: "2023-08-02T00:00:00Z",
  abstract_url: "https://arxiv.org/abs/1706.03762v7",
  pdf_url: null,
};
const collection = (items: unknown[]) => ({
  items,
  page: 1,
  limit: 20,
  has_next: false,
});
const response = (body: unknown, status = 200) =>
  new Response(status === 204 ? null : JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
beforeEach(() => {
  state.user = {
    uid: "reader-a",
    getIdToken: vi.fn().mockResolvedValue("test-token"),
  };
});

it("allows signing in again when a persisted identity has a rejected token", () => {
  render(
    <MemoryRouter initialEntries={["/sign-in?reauth=true"]}>
      <SignInPage />
    </MemoryRouter>,
  );
  expect(
    screen.getByRole("heading", { name: "Welcome back, curious mind." }),
  ).toBeInTheDocument();
  expect(screen.getByRole("textbox", { name: "Email address" })).toBeEnabled();
});

it("requires confirmation before clearing history and handles an empty 204", async () => {
  let cleared = false;
  const fetch = vi
    .fn()
    .mockImplementation(async (_url: string, options: RequestInit) => {
      if (options.method === "DELETE") {
        cleared = true;
        return response(null, 204);
      }
      return response(
        collection(
          cleared
            ? []
            : [
                {
                  paper_id: "1706.03762",
                  paper,
                  viewed_at: "2026-11-28T12:00:00Z",
                },
              ],
        ),
      );
    });
  vi.stubGlobal("fetch", fetch);
  render(
    <MemoryRouter initialEntries={["/library?tab=history"]}>
      <LibraryPage />
    </MemoryRouter>,
  );
  await screen.findByRole("heading", { name: paper.title });
  await userEvent.click(screen.getByRole("button", { name: "Clear history" }));
  expect(cleared).toBe(false);
  await userEvent.click(screen.getByRole("button", { name: "Confirm" }));
  await screen.findByText("A fresh reading list");
  expect(cleared).toBe(true);
});

it("creates, pauses, and removes a subscription using the API contract", async () => {
  let items: {
    id: number;
    query: string;
    category: string;
    enabled: boolean;
  }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn().mockImplementation(async (_url: string, options: RequestInit) => {
      const body = options.body ? JSON.parse(String(options.body)) : {};
      if (options.method === "POST") {
        items = [{ id: 1, ...body, enabled: true }];
        return response(items[0]);
      }
      if (options.method === "PATCH") {
        items[0].enabled = body.enabled;
        return response(items[0]);
      }
      if (options.method === "DELETE") {
        items = [];
        return response(null, 204);
      }
      return response({ items });
    }),
  );
  render(
    <MemoryRouter>
      <SubscriptionsPage />
    </MemoryRouter>,
  );
  await screen.findByText("Follow your first idea");
  await userEvent.type(
    screen.getByRole("textbox", { name: "Keywords" }),
    "transformer",
  );
  await userEvent.type(
    screen.getByRole("textbox", { name: "arXiv category" }),
    "cs.CL",
  );
  await userEvent.click(screen.getByRole("button", { name: "Follow topic" }));
  await screen.findByRole("heading", { name: "transformer" });
  await userEvent.click(screen.getByRole("button", { name: "Pause" }));
  await screen.findByRole("button", { name: "Resume" });
  expect(items[0]).toMatchObject({
    query: "transformer",
    category: "cs.CL",
    enabled: false,
  });
  await userEvent.click(screen.getByRole("button", { name: "Resume" }));
  await screen.findByRole("button", { name: "Pause" });
  expect(items[0].enabled).toBe(true);
  await userEvent.click(
    screen.getByRole("button", { name: "Remove subscription transformer" }),
  );
  await userEvent.click(screen.getByRole("button", { name: "Confirm" }));
  await screen.findByText("Follow your first idea");
});

it("marks a notification read and refreshes the header count", async () => {
  let read = false;
  const refreshCount = vi.fn();
  vi.stubGlobal(
    "fetch",
    vi.fn().mockImplementation(async (_url: string, options: RequestInit) => {
      if (options.method === "PATCH") {
        read = JSON.parse(String(options.body)).read;
        return response({ id: 1, read_at: "2026-11-28T12:00:00Z" });
      }
      return response({
        ...collection([
          {
            id: 1,
            paper_id: "1706.03762",
            paper,
            created_at: "2026-11-28T12:00:00Z",
            read_at: read ? "2026-11-28T12:00:00Z" : null,
          },
        ]),
        unread_count: read ? 0 : 1,
      });
    }),
  );
  render(
    <MemoryRouter>
      <NotificationsPage refreshCount={refreshCount} />
    </MemoryRouter>,
  );
  await userEvent.click(
    await screen.findByRole("button", { name: "Mark as read" }),
  );
  await screen.findByRole("button", { name: "Mark as unread" });
  expect(screen.getByText("0 unread")).toBeInTheDocument();
  expect(refreshCount).toHaveBeenCalledTimes(1);
});

it("saves a paper, records history, and creates then edits a comment", async () => {
  let saved = false;
  let history = 0;
  let comments: Record<string, unknown>[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn().mockImplementation(async (url: string, options: RequestInit) => {
      const body = options.body ? JSON.parse(String(options.body)) : {};
      if (url.startsWith("/api/papers")) return response(paper);
      if (url.startsWith("/api/engagement")) return response({ saved, liked: false, likes: 0, favorites: saved ? 1 : 0, comments: comments.length });
      if (url === "/api/favorites") {
        saved = true;
        return response({ paper_id: "1706.03762" });
      }
      if (url === "/api/history") {
        history++;
        return response({ paper_id: "1706.03762" });
      }
      if (url === "/api/comments" && options.method === "POST") {
        comments = [
          {
            id: 1,
            paper_id: "1706.03762",
            parent_id: null,
            body: body.body,
            author: { display_name: "Reader" },
            created_at: "2026-11-28T12:00:00Z",
            updated_at: "2026-11-28T12:00:00Z",
            deleted: false,
            can_edit: true,
            reply_count: 0,
          },
        ];
        return response(comments[0], 201);
      }
      if (url === "/api/comments/1" && options.method === "PATCH") {
        comments[0].body = body.body;
        return response(comments[0]);
      }
      return response(collection(comments));
    }),
  );
  render(
    <MemoryRouter initialEntries={["/paper?id=1706.03762v7"]}>
      <PaperPage />
    </MemoryRouter>,
  );
  const save = await screen.findByRole("button", { name: "Save to library" });
  await waitFor(() => expect(save).toBeEnabled());
  await userEvent.click(save);
  await screen.findByRole("button", { name: "Saved to library" });
  expect(history).toBe(1);
  expect(screen.getByRole("link", { name: "Open on arXiv" })).toHaveAttribute(
    "href",
    paper.abstract_url,
  );
  await userEvent.type(
    screen.getByRole("textbox", { name: "Join the discussion" }),
    "Useful reading.",
  );
  await userEvent.click(screen.getByRole("button", { name: "Post comment" }));
  await screen.findByText("Useful reading.");
  await userEvent.click(screen.getByRole("button", { name: "Edit" }));
  await userEvent.clear(screen.getByRole("textbox", { name: "Edit comment" }));
  await userEvent.type(
    screen.getByRole("textbox", { name: "Edit comment" }),
    "Updated perspective.",
  );
  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  await screen.findByText("Updated perspective.");
});

it("immediately removes the previous user library when the account changes", async () => {
  let resolveNew: (response: Response) => void = () => {};
  vi.stubGlobal(
    "fetch",
    vi.fn().mockImplementation(async (url: string) => {
      if (url.startsWith("/api/notifications"))
        return response({ ...collection([]), unread_count: 0 });
      if (state.user?.uid === "reader-b")
        return new Promise<Response>((resolve) => {
          resolveNew = resolve;
        });
      return response(
        collection([
          { paper_id: "1706.03762", paper, saved_at: "2026-11-28T12:00:00Z" },
        ]),
      );
    }),
  );
  const { rerender } = render(
    <MemoryRouter initialEntries={["/library"]}>
      <App />
    </MemoryRouter>,
  );
  await screen.findByRole("heading", { name: paper.title });
  state.user = {
    uid: "reader-b",
    getIdToken: vi.fn().mockResolvedValue("other-token"),
  };
  rerender(
    <MemoryRouter initialEntries={["/library"]}>
      <App />
    </MemoryRouter>,
  );
  expect(
    screen.queryByRole("heading", { name: paper.title }),
  ).not.toBeInTheDocument();
  await waitFor(() =>
    expect(screen.getByRole("status")).toHaveTextContent("Loading"),
  );
  resolveNew(response(collection([])));
  await screen.findByText("Your next favorite is waiting");
});

it("filters unread notifications and clears the list when all are read", async () => {
  let read = false;
  const refreshCount = vi.fn();
  const fetch = vi.fn(async (url: string, options: RequestInit) => {
    if (options.method === "PATCH") {
      expect(url).toBe("/api/notifications");
      expect(JSON.parse(String(options.body))).toEqual({ read: true });
      read = true;
      return response({ updated: 1 });
    }
    const unread = new URL(url, "http://localhost").searchParams.get("unread") === "true";
    return response({ ...collection(unread && read ? [] : [{ id: 1, paper, created_at: "2026-11-28T12:00:00Z", read_at: read ? "2026-11-28T12:00:00Z" : null }]), unread_count: read ? 0 : 1 });
  });
  vi.stubGlobal("fetch", fetch);
  render(<MemoryRouter><NotificationsPage refreshCount={refreshCount} /></MemoryRouter>);
  await screen.findByText("1 unread");
  await userEvent.click(screen.getByRole("link", { name: "Unread" }));
  await waitFor(() => expect(fetch).toHaveBeenCalledWith("/api/notifications?page=1&unread=true", expect.anything()));
  await userEvent.click(screen.getByRole("button", { name: "Mark all as read" }));
  await screen.findByText("You're all caught up");
  expect(screen.getByText("0 unread")).toBeInTheDocument();
  expect(refreshCount).toHaveBeenCalled();
});

it("posts one-level replies and deletes only an editable comment", async () => {
  const parent = { id: 1, paper_id: "1706.03762", parent_id: null, body: "Parent thought", author: { display_name: "Reader" }, created_at: "2026-11-28T12:00:00Z", updated_at: "2026-11-28T12:00:00Z", deleted: false, can_edit: false, reply_count: 0 };
  let replies: Record<string, unknown>[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, options: RequestInit) => {
    if (options.method === "POST") {
      const body = JSON.parse(String(options.body));
      expect(body.parent_id).toBe(1);
      replies = [{ ...parent, id: 2, parent_id: 1, body: body.body, can_edit: true }];
      parent.reply_count = 1;
      return response(replies[0], 201);
    }
    if (options.method === "DELETE") {
      expect(url).toBe("/api/comments/2");
      replies = [];
      parent.reply_count = 0;
      return response(null, 204);
    }
    return response(collection(url.includes("parent_id=1") ? replies : [parent]));
  }));
  render(<MemoryRouter><Discussion paperId="1706.03762" /></MemoryRouter>);
  await userEvent.click(await screen.findByRole("button", { name: "Reply" }));
  expect(screen.queryByRole("button", { name: "Edit" })).not.toBeInTheDocument();
  await userEvent.type(screen.getByRole("textbox", { name: "Your reply" }), "A test reply");
  await userEvent.click(screen.getByRole("button", { name: "Post reply" }));
  await screen.findByText("A test reply");
  expect(screen.getAllByRole("button", { name: "Edit" })).toHaveLength(1);
  await userEvent.click(screen.getByRole("button", { name: "Delete" }));
  await userEvent.click(screen.getByRole("button", { name: "Confirm" }));
  await waitFor(() => expect(screen.queryByText("A test reply")).not.toBeInTheDocument());
  expect(screen.getByText("Parent thought")).toBeInTheDocument();
});
