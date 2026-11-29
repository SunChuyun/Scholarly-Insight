import { useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  Search,
  SlidersHorizontal,
  BookOpen,
  Radio,
  Bookmark,
} from "lucide-react";
import { useResource } from "../api/hooks";
import type { SearchResults } from "../types";
import { PaperCard } from "../components/PaperCard";
import { Empty, ErrorNotice, Loading, Pagination } from "../components/ui";

const topics = [
  { name: "Artificial intelligence", category: "cs.AI" },
  { name: "Machine learning", category: "cs.LG" },
  { name: "Computer vision", category: "cs.CV" },
  { name: "Computation & language", category: "cs.CL" },
  { name: "Quantitative finance", category: "q-fin.ST" },
  { name: "Quantum physics", category: "quant-ph" },
];
export const searchFields = [
  "q",
  "author",
  "category",
  "from_date",
  "to_date",
] as const;
export function searchParamsFromForm(form: HTMLFormElement, sort: string) {
  const values = new FormData(form);
  const next = new URLSearchParams();
  searchFields.forEach((key) => {
    const value = String(values.get(key) || "").trim();
    if (value) next.set(key, value);
  });
  if (sort !== "relevance") next.set("sort", sort);
  return next;
}
function SearchForm({
  params,
  submit,
}: {
  params: URLSearchParams;
  submit: (params: URLSearchParams) => void;
}) {
  const [expanded, setExpanded] = useState(
    searchFields.slice(1).some((key) => params.has(key)),
  );
  const [validation, setValidation] = useState("");
  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const next = searchParamsFromForm(
      event.currentTarget,
      params.get("sort") || "relevance",
    );
    if (!searchFields.some((key) => next.has(key))) {
      setValidation("Enter a keyword or choose at least one filter.");
      return;
    }
    if (
      next.get("from_date") &&
      next.get("to_date") &&
      next.get("from_date")! > next.get("to_date")!
    ) {
      setValidation("The start date must be before the end date.");
      return;
    }
    setValidation("");
    submit(next);
  }
  return (
    <form className="search-form" onSubmit={onSubmit}>
      <div className="search-bar">
        <Search size={22} />
        <label className="sr-only" htmlFor="query">
          Search papers
        </label>
        <input
          id="query"
          name="q"
          defaultValue={params.get("q") || ""}
          maxLength={300}
          placeholder="Search papers, ideas, or a research question"
        />
        <button className="button primary" type="submit">
          Search
        </button>
      </div>
      <div className="search-options">
        <span>Discover research on arXiv</span>
        <button
          type="button"
          className="text-button"
          aria-expanded={expanded}
          aria-controls="search-filters"
          onClick={() => setExpanded(!expanded)}
        >
          <SlidersHorizontal size={16} /> Advanced filters
        </button>
      </div>
      <div id="search-filters" className="filter-grid" hidden={!expanded}>
        <label>
          Author
          <input
            name="author"
            maxLength={120}
            defaultValue={params.get("author") || ""}
            placeholder="e.g. Ashish Vaswani"
          />
        </label>
        <label>
          arXiv category
          <input
            name="category"
            defaultValue={params.get("category") || ""}
            placeholder="e.g. cs.AI"
            maxLength={40}
            list="categories"
          />
        </label>
        <label>
          Submitted from
          <input
            name="from_date"
            type="date"
            min="1991-01-01"
            defaultValue={params.get("from_date") || ""}
          />
        </label>
        <label>
          Submitted to
          <input
            name="to_date"
            type="date"
            min="1991-01-01"
            defaultValue={params.get("to_date") || ""}
          />
        </label>
      </div>
      <datalist id="categories">
        {topics.map((topic) => (
          <option key={topic.category} value={topic.category}>
            {topic.name}
          </option>
        ))}
      </datalist>
      {validation && (
        <p className="field-error" role="alert">
          {validation}
        </p>
      )}
    </form>
  );
}
export function SearchPage() {
  const [params, setParams] = useSearchParams();
  const active = searchFields.some((key) => Boolean(params.get(key)));
  const query = new URLSearchParams();
  [...searchFields, "sort", "page"].forEach((key) => {
    if (params.get(key)) query.set(key, params.get(key)!);
  });
  const results = useResource<SearchResults>(
    active ? `/search?${query}` : null,
  );
  function changePage(page: number) {
    const next = new URLSearchParams(params);
    next.set("page", String(page));
    setParams(next);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }
  return (
    <>
      <section className={`search-hero ${active ? "compact" : ""}`}>
        <p className="eyebrow">A workspace for curious minds</p>
        <h1>
          Great research starts <br />
          with a little <em>insight.</em>
        </h1>
        <p className="subtitle">
          Find your next paper. Follow an idea. Make connections.
        </p>
        <SearchForm
          key={params.toString()}
          params={params}
          submit={setParams}
        />
      </section>
      {active ? (
        <section aria-label="Search results">
          <div className="results-heading">
            <div>
              <p className="eyebrow">Discover</p>
              <h2>
                {results.data
                  ? `${results.data.total.toLocaleString()} papers found`
                  : "Search results"}
              </h2>
            </div>
            <label className="sort-control">
              Sort by
              <select
                aria-label="Sort results"
                value={params.get("sort") || "relevance"}
                onChange={(event) => {
                  const next = new URLSearchParams(params);
                  next.set("sort", event.target.value);
                  next.delete("page");
                  setParams(next);
                }}
              >
                <option value="relevance">Relevance</option>
                <option value="submitted_desc">Newest submitted</option>
                <option value="updated_desc">Recently updated</option>
              </select>
            </label>
          </div>
          <div className="active-filters">
            {searchFields
              .filter((key) => params.get(key))
              .map((key) => (
                <span className="filter-chip" key={key}>
                  {key === "q" ? "Keyword" : key.replace("_", " ")}:{" "}
                  {params.get(key)}
                </span>
              ))}
            <Link className="text-button" to="/search">
              Clear search
            </Link>
          </div>
          {results.loading && (
            <Loading label="Searching arXiv… This can take a few seconds." />
          )}
          <ErrorNotice error={results.error} retry={results.reload} />
          {results.data &&
            (results.data.items.length ? (
              <div className="paper-list">
                {results.data.items.map((paper) => (
                  <PaperCard key={paper.id} paper={paper} />
                ))}
              </div>
            ) : (
              <Empty title="No papers found" search>
                <p>Try a broader keyword or remove a filter.</p>
              </Empty>
            ))}
          {results.data && (
            <Pagination
              page={results.data.page}
              hasNext={results.data.has_next}
              totalPages={results.data.total_pages}
              onChange={changePage}
            />
          )}
        </section>
      ) : (
        <>
          <section className="topic-section">
            <div className="section-heading">
              <h2>Where will your curiosity take you?</h2>
              <span>Explore a field</span>
            </div>
            <div className="topic-grid">
              {topics.map((topic, index) => (
                <Link
                  className="topic-card"
                  key={topic.category}
                  to={`/search?category=${topic.category}`}
                >
                  <span className={`topic-symbol symbol-${index}`}>
                    <BookOpen size={22} strokeWidth={1.5} />
                  </span>
                  <div>
                    <h3>{topic.name}</h3>
                    <span>{topic.category}</span>
                  </div>
                </Link>
              ))}
            </div>
          </section>
          <section className="workspace-intro">
            <div>
              <p className="eyebrow">Less searching. More understanding.</p>
              <h2>A home for your next big idea.</h2>
              <p>
                Keep your reading together and stay connected to the work that
                moves your field forward.
              </p>
            </div>
            <Link to="/library">
              <Bookmark size={24} />
              <h3>Your reading, organized</h3>
              <p>Save papers and pick up where you left off.</p>
            </Link>
            <Link to="/subscriptions">
              <Radio size={24} />
              <h3>Stay close to your field</h3>
              <p>Follow topics and catch new research.</p>
            </Link>
          </section>
        </>
      )}
    </>
  );
}
