import { describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useLocation } from "react-router-dom";
vi.mock("../auth/firebase", () => ({ auth: null }));
import { SearchPage } from "../pages/SearchPage";
import { safeReturnPath } from "../pages/AuthPages";
import { useResource } from "../api/hooks";
import { ErrorNotice, paperPath } from "../components/ui";
import { ApiError } from "../api/client";

const response = (body: unknown) =>
  new Response(JSON.stringify(body), {
    headers: { "Content-Type": "application/json" },
  });
const emptyResults = {
  items: [],
  page: 1,
  total: 0,
  total_pages: 0,
  has_next: false,
};
function Location() {
  return <output data-testid="location">{useLocation().search}</output>;
}
describe("Search behavior", () => {
  it("does not query arXiv until a search is submitted", async () => {
    const fetch = vi.fn().mockResolvedValue(response(emptyResults));
    vi.stubGlobal("fetch", fetch);
    render(
      <MemoryRouter>
        <SearchPage />
        <Location />
      </MemoryRouter>,
    );
    await userEvent.type(
      screen.getByRole("textbox", { name: "Search papers" }),
      "transformer",
    );
    expect(fetch).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "Search" }));
    await screen.findByText("No papers found");
    expect(screen.getByTestId("location")).toHaveTextContent("?q=transformer");
    expect(fetch).toHaveBeenCalledTimes(1);
  });
  it("preserves filters and resets pagination when sorting", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(async () => response(emptyResults)),
    );
    render(
      <MemoryRouter
        initialEntries={["/search?q=transformer&category=cs.AI&page=3"]}
      >
        <SearchPage />
        <Location />
      </MemoryRouter>,
    );
    await userEvent.selectOptions(
      screen.getByRole("combobox", { name: "Sort results" }),
      "submitted_desc",
    );
    expect(screen.getByTestId("location")).toHaveTextContent(
      "q=transformer&category=cs.AI&sort=submitted_desc",
    );
    expect(screen.getByTestId("location")).not.toHaveTextContent("page=");
  });
  it("validates blank queries without making a request", async () => {
    const fetch = vi.fn();
    vi.stubGlobal("fetch", fetch);
    render(
      <MemoryRouter>
        <SearchPage />
      </MemoryRouter>,
    );
    await userEvent.click(screen.getByRole("button", { name: "Search" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Enter a keyword");
    expect(fetch).not.toHaveBeenCalled();
  });
  it("encodes legacy arXiv IDs and prevents external return redirects", () => {
    expect(paperPath("hep-th/9901001v2")).toBe("/paper?id=hep-th%2F9901001v2");
    expect(safeReturnPath("//evil.example")).toBe("/library");
    expect(safeReturnPath("/\\evil.example")).toBe("/library");
    expect(safeReturnPath("/paper?id=1706.03762")).toBe("/paper?id=1706.03762");
  });
});
it("ignores late responses after a newer query starts", async () => {
  const pending: Record<string, (value: Response) => void> = {};
  vi.stubGlobal(
    "fetch",
    vi.fn().mockImplementation(
      (url: string) =>
        new Promise<Response>((resolve) => {
          pending[url] = resolve;
        }),
    ),
  );
  function Resource({ path }: { path: string }) {
    const result = useResource<{ title: string }>(path);
    return <p>{result.data?.title || "Loading"}</p>;
  }
  const { rerender } = render(<Resource path="/old" />);
  rerender(<Resource path="/new" />);
  pending["/api/new"](response({ title: "New results" }));
  await screen.findByText("New results");
  pending["/api/old"](response({ title: "Stale results" }));
  await waitFor(() =>
    expect(screen.getByText("New results")).toBeInTheDocument(),
  );
  expect(screen.queryByText("Stale results")).not.toBeInTheDocument();
});
it("disables retries during the server requested cooldown", () => {
  render(
    <MemoryRouter>
      <ErrorNotice
        error={new ApiError("Busy", 503, "SEARCH_BUSY", Date.now() + 30000)}
        retry={vi.fn()}
      />
    </MemoryRouter>,
  );
  expect(screen.getByRole("button", { name: /Try again in/ })).toBeDisabled();
});
