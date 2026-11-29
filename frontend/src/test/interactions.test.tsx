import { it, expect, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useLocation } from "react-router-dom";
const state = vi.hoisted(() => ({ user: null as null | { uid: string; getIdToken: () => Promise<string> } }));
vi.mock("../auth/firebase", () => ({ auth: { get currentUser() { return state.user; } } }));
vi.mock("../auth/AuthProvider", () => ({ useAuth: () => ({ user: state.user, loading: false }) }));
import { PaperInteractions } from "../components/PaperInteractions";
const response = (body: unknown) => new Response(JSON.stringify(body), { headers: { "Content-Type": "application/json" } });
function Location() { return <output>{useLocation().pathname}</output>; }

it("shows public counts, opens comments for guests and sends likes to sign-in", async () => {
  state.user = null;
  const fetch = vi.fn(async (url: string) => response(url.startsWith("/api/engagement") ? { likes: 4, favorites: 2, comments: 0, liked: false, saved: false } : { items: [], page: 1, has_next: false }));
  vi.stubGlobal("fetch", fetch);
  render(<MemoryRouter><PaperInteractions paperId="1706.03762" /><Location /></MemoryRouter>);
  await screen.findByRole("button", { name: "Like 4" });
  expect(screen.getByRole("button", { name: "Save to library" })).toHaveTextContent("2");
  await userEvent.click(screen.getByRole("button", { name: "Comments 0" }));
  await screen.findByText("An idea worth discussing");
  expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Like 4" }));
  expect(screen.getByText("/sign-in")).toBeInTheDocument();
  expect(fetch.mock.calls.every(([url]) => !url.startsWith("/api/likes"))).toBe(true);
});

it("updates like and favorite totals after saving and undoing each action", async () => {
  state.user = { uid: "alice", getIdToken: async () => "token" };
  let liked = false, saved = false;
  const fetch = vi.fn(async (url: string, options: RequestInit) => {
    if (url.startsWith("/api/likes")) liked = options.method === "PUT";
    if (url.startsWith("/api/favorites")) saved = options.method === "PUT";
    return response({ liked, saved, likes: liked ? 1 : 0, favorites: saved ? 1 : 0, comments: 0 });
  });
  vi.stubGlobal("fetch", fetch);
  render(<MemoryRouter><PaperInteractions paperId="1706.03762" /></MemoryRouter>);
  await userEvent.click(await screen.findByRole("button", { name: "Like 0" }));
  const likedButton = await screen.findByRole("button", { name: "Liked 1" });
  expect(likedButton).toHaveAttribute("aria-pressed", "true");
  await userEvent.click(likedButton);
  await screen.findByRole("button", { name: "Like 0" });
  await userEvent.click(screen.getByRole("button", { name: "Save to library" }));
  const savedButton = await screen.findByRole("button", { name: "Saved to library" });
  expect(savedButton).toHaveTextContent("1");
  await userEvent.click(savedButton);
  await waitFor(() => expect(screen.getByRole("button", { name: "Save to library" })).toHaveTextContent("0"));
});
