# Backend and frontend integration guide

## Local setup

Run these commands from the repository root using Python 3.12.

```bash
python -m pip install -r requirements.txt
python -m backend.app
```

The server listens at `http://127.0.0.1:8000`. Startup applies Alembic migrations, opens the default `instance/scholarly.sqlite3` database, and starts the subscription scheduler. `GET /api/health` checks process reachability and `GET /api/ready` checks database connectivity and schema availability. To apply migrations separately, run `python -m flask --app backend.app init-db`.

### Sign in locally

1. Run `npx --yes firebase-tools@15.37.0 emulators:start --only auth --project demo-scholarly-insight` from the repository root. The emulator listens on `127.0.0.1:9099`.
2. Start the backend with `FIREBASE_AUTH_EMULATOR_HOST=127.0.0.1:9099 python -m backend.app`.
3. In the React app, install the Firebase web SDK. Use `initializeApp({projectId: "demo-scholarly-insight", apiKey: "demo-key", authDomain: "demo-scholarly-insight.firebaseapp.com"})` and call `connectAuthEmulator(getAuth(app), "http://127.0.0.1:9099")` before the first auth operation. Use the Firebase email/password SDK methods to create and sign in to a test account.

The demo project uses local resources. Search and public paper details also work with just the backend running. In production, Firebase owns registration, password reset, token refresh, and sign-out. Send the current Firebase ID token as `Authorization: Bearer <id-token>` on authenticated requests. Use `getIdToken()` from the Firebase Web SDK. On `401`, refresh or prompt for sign-in. Replay a mutation only if its API contract makes a retry safe.

## Frontend pages

The paths below are React Router suggestions. All API requests go to the backend under `/api`. Set the API base URL in one place and keep URL parameters for search and detail pages. Vite's development proxy can forward `/api` to `http://127.0.0.1:8000`. Direct browser access from `localhost:5173` and `127.0.0.1:5173` is permitted in development.

| Page | Route | Interactions |
| --- | --- | --- |
| Search | `/search` | Submit keywords or filters, change sort, and move between result pages. Reset to page one when the query changes. Keep the filters in the URL and discard stale responses when a newer search starts. |
| Paper detail | `/paper?id=…` | Show the title, abstract, authors, categories, submitted date, updated date, and arXiv links. Encode the ID in the URL to preserve legacy IDs that contain a slash. Signed-in users can save or unsave a paper, record a view after the detail loads, and post comments or one-level replies. |
| Sign-in and account | `/sign-in` and `/account` | Register or sign in through Firebase, load and edit the application display name, and sign out through Firebase. |
| Library | `/library` | Show Favorites and History tabs. Open a saved paper, remove a favorite or history item, or clear history after confirming the action in the UI. |
| Subscriptions | `/subscriptions` | Follow a category, a keyword query, or both. List, pause, resume, or remove follows. |
| Notifications | `/notifications` | Show alert cards and the unread count. Filter unread items, open a paper, and mark items as read or unread. |

Show loading, empty, and failure states separately. Render paper metadata and comment bodies as text. Show a retry action for temporary lookup failures and honor `Retry-After` when present. Clear personal data held in frontend state on sign-out or account change.

## API contracts

### Shared formats

Except for `204 No Content`, application endpoints return JSON. Treat non-JSON responses from the HTTP server or proxy as transport errors. Use `Content-Type: application/json` with write bodies. Most collection endpoints accept `page` (default 1, maximum 1000) and `limit` (default 20, maximum 50). They return `{ "items": [], "page": 1, "limit": 20, "has_next": false }`. Application timestamps use UTC ISO 8601. The server derives ownership from the verified UID.

Errors have the following shape.

```json
{"error":{"code":"SEARCH_BUSY","message":"Paper lookup is busy. Please try again shortly."}}
```

| Status | Client behavior |
| --- | --- |
| 400 | Correct request parameters or payload. |
| 401 | Sign in or refresh the Firebase token. |
| 403 | The caller lacks permission for the operation. |
| 404 | The paper or owned resource could not be found. |
| 409 | Refresh the affected state or correct a conflict, such as a deleted parent comment. |
| 413 | Reduce the request payload. |
| 502 | The upstream paper feed failed or was invalid. |
| 503 | Retry later. Handle `SEARCH_BUSY`, `UPSTREAM_ERROR`, `AUTH_UNAVAILABLE`, or `DATABASE_UNAVAILABLE` as appropriate. |
| 504 | Offer a retry after the lookup deadline or an upstream timeout. |

### Discovery

| Request | Details |
| --- | --- |
| `GET /api/search` | Parameters are `q` (up to 300 characters), `author` (up to 120), `category` (such as `cs.AI`), `from_date` and `to_date` (inclusive `YYYY-MM-DD` dates in UTC), `sort`, and `page`. Supply at least one keyword or filter. Sort values are `relevance` (default), `submitted_desc`, and `updated_desc`. One-sided date ranges use 1991-01-01 or today's UTC date for the omitted bound. |
| `GET /api/papers?id=1706.03762` | Returns one paper object. Accepts a stable or versioned arXiv ID. A well-formed ID that arXiv cannot find returns `404 PAPER_NOT_FOUND`. |

Search returns `query`, `page`, `page_size`, `total`, `total_pages`, `has_previous`, `has_next`, and `items`. The page size is 20. `total` is the upstream count, with navigation capped at 250 pages. An in-range page without results returns an empty `items` array. Filters apply to the upstream query, so the counts correspond to the requested criteria.

Search items and detail responses share this paper shape.

```json
{
  "id": "1706.03762v7",
  "title": "Attention Is All You Need",
  "authors": ["Ashish Vaswani"],
  "abstract": "An excerpt goes here.",
  "submitted_at": "2017-06-12T17:57:34Z",
  "updated_at": "2023-08-02T00:00:00Z",
  "categories": ["cs.CL"],
  "abstract_url": "https://arxiv.org/abs/1706.03762v7",
  "pdf_url": "https://arxiv.org/pdf/1706.03762v7"
}
```

The example abbreviates the metadata. `pdf_url` can be `null`. Use `abstract_url` in that case. `submitted_at` refers to the date of submission to arXiv. Favorites, history, alerts, and discussions group all versions of the same paper under its stable `paper_id`.

### Account and library

All routes in this section require a token.

| Request | Body or parameters | Response |
| --- | --- | --- |
| `GET /api/me` | | `uid`, `display_name`, `email`, `email_verified`, `created_at` |
| `PATCH /api/me` | `{"display_name":"Ana Example"}`, up to 80 characters | Updated account |
| `GET /api/favorites` | Collection pagination | Items with `paper_id`, `saved_at`, and embedded `paper` |
| `GET /api/favorites/status` | `paper_id` query parameter | `{"paper_id":"1706.03762","saved":true}` |
| `PUT /api/favorites` | `{"paper_id":"1706.03762v7"}` | `paper_id` and `saved_at`. Repeated saves preserve the timestamp. |
| `DELETE /api/favorites` | `paper_id` query parameter | `204` |
| `GET /api/history` | Collection pagination | Items with `paper_id`, `viewed_at`, and embedded `paper` |
| `POST /api/history` | `{"paper_id":"1706.03762v7"}` | `paper_id` and `viewed_at`. A repeat view updates one record. |
| `DELETE /api/history` | `paper_id` query parameter | `204` |
| `DELETE /api/history/all` | | `204` |

### Subscriptions and notifications

All routes in this section require a token.

| Request | Body or parameters | Response |
| --- | --- | --- |
| `GET /api/subscriptions` | | `{"items":[…]}` |
| `POST /api/subscriptions` | `{"query":"transformer","category":"cs.CL"}`. Either field can be omitted. | Creates or resumes a follow and returns `id`, `query`, `category`, `enabled`, and `enabled_at`. |
| `PATCH /api/subscriptions/{id}` | `{"enabled":false}` (or `true`) | Updated subscription |
| `DELETE /api/subscriptions/{id}` | | `204` |
| `GET /api/notifications` | Collection pagination and optional `unread=true` | Items with `id`, `paper_id`, embedded `paper`, `created_at`, and nullable `read_at`. The top-level `unread_count` covers the full inbox. |
| `PATCH /api/notifications/{id}` | `{"read":true}` (or `false`) | `id` and `read_at` |
| `PATCH /api/notifications` | `{"read":true}` | `{"updated":3}` giving the number changed |

A user can save up to 20 subscriptions. Topic checks share results across followers. The first successful check sets a baseline without sending historical alerts. Subsequent successful checks give each eligible user at most one notification per stable paper ID, including when it matches multiple topics. Pausing stops future notifications while retaining the subscriber's inbox. After a failed or interrupted check, the next run resumes from the last successful checkpoint and checks an overlapping date range.

### Paper discussions

| Request | Body or parameters | Response |
| --- | --- | --- |
| `GET /api/comments` | `paper_id`, optional `parent_id` to expand a thread, and collection pagination | Comment objects. An optional token adds the caller's `can_edit` permission. |
| `POST /api/comments` | `{"paper_id":"1706.03762","body":"A useful paper.","parent_id":12}`. Omit `parent_id` for a top-level comment. | `201` with the created comment |
| `PATCH /api/comments/{id}` | `{"body":"Revised comment."}` | Updated comment |
| `DELETE /api/comments/{id}` | | `204` |

A comment contains `id`, `paper_id`, nullable `parent_id`, nullable `body`, nullable `author` with its `display_name`, `created_at`, `updated_at`, `deleted`, `can_edit`, and `reply_count`. Signed-in users can write up to 2,000 characters per comment and one level of replies. Authors control their own edits and deletions. A deleted comment retains its place in the thread with an empty author and body so existing replies remain readable.

## Concurrency and verification

By default the backend caches up to 512 search and paper results for 24 hours and shares in-progress lookups by complete query key. The single arXiv worker accepts up to three distinct pending interactive lookups and up to 12 waiting HTTP requests, with a 12-second wait limit per caller. The WSGI server has 16 threads. The upstream client permits one active connection and separates request starts by at least three seconds. The scheduler can queue one additional lookup behind interactive work already in the queue. Cache hits and health checks are served independently of the upstream queue.

Run the maintained offline test modules together.

```bash
python -m unittest backend.tests.test_api backend.tests.test_arxiv_client \
  backend.tests.test_discovery backend.tests.test_workspace -v
```

The suite covers parsing and API errors, concurrent identical searches, queue overload and timeouts, cache expiration, user isolation, persistent and idempotent writes, discussion permissions, and scheduling failure recovery. It uses simulated arXiv responses and a disposable SQLite database. Separate checks exercised a Firebase emulator sign-in with two accounts, a temporary PostgreSQL database, real arXiv search and details, and the running scheduler's first baseline.

The following local Waitress measurements use synthetic Atom responses with an 80 ms upstream delay. The baseline is commit `c32ae96`.

| Scenario | HTTP results | Upstream requests | Slowest response |
| --- | --- | --- | --- |
| Three identical cold requests, baseline | 3 × 200 | 3 | 6.11 s |
| Three identical cold requests, current | 3 × 200 | 1 | 0.10 s |
| Twenty identical requests with a warm cache | 20 × 200 | 0 | 0.01 s |
| Twenty distinct cold requests, current | 3 × 200, 17 × 503 | 3 | 9.01 s |

Keep burst tests on a mock upstream. Use occasional real arXiv calls to check connectivity and feed compatibility. Hosting, network latency, and search mix will affect observed response times.

## Production configuration

Serve HTTPS through the hosting platform or a reverse proxy. Run `python -m backend.app` as one persistent WSGI process so the subscription scheduler shares its in-process arXiv coordinator with user requests. Additional processes or replicas require shared upstream coordination before starting them. An idle or suspended service resumes from its database checkpoint when it wakes.

| Setting | Use |
| --- | --- |
| `SCHOLARLY_ENV` | Set `production` for hosted use. |
| `PORT` / `SCHOLARLY_HOST` | Listen port (default 8000). Production binds to `0.0.0.0` by default. |
| `FIREBASE_PROJECT_ID` | Real Firebase project ID. Register the web app and enable the provider used by the frontend. |
| `GOOGLE_APPLICATION_CREDENTIALS` | Use the host's Application Default Credentials or supply the path to a mounted service-account credential. The identity must be able to verify users and check revocation. |
| `DATABASE_URL` | Use a persistent SQLite file for a single host, or a PostgreSQL DSN. Hosted PostgreSQL commonly uses `postgresql+psycopg://…?sslmode=require`. |
| `SCHOLARLY_CORS_ORIGINS` | Comma-separated frontend origins for cross-origin use. Use an empty value for a same-origin deployment. |

Keep `FIREBASE_AUTH_EMULATOR_HOST` unset when deploying. Emulator mode is restricted to loopback development with a demo project. Store credentials in the host's secret configuration. Verify `/api/ready`, a real search, sign-in, and data survival after a restart on the target host.

[Firebase Auth Emulator](https://firebase.google.com/docs/emulator-suite/connect_auth) · [Firebase token verification](https://firebase.google.com/docs/auth/admin/verify-id-tokens) · [arXiv API manual](https://info.arxiv.org/help/api/user-manual.html) · [arXiv API terms](https://info.arxiv.org/help/api/tou.html)

### Public paper engagement

`GET /api/engagement?paper_id=...` returns `likes`, `favorites`, and `comments` totals for everyone, plus `liked` and `saved` for the signed-in reader (false for guests). Comment totals include replies and exclude deleted comments. Paper versions share the same totals. No reader identities or private library contents are exposed.

Authenticated readers use `PUT /api/likes` with `{"paper_id":"..."}` to like a paper and `DELETE /api/likes?paper_id=...` to undo it. Repeated requests are idempotent. Favorites continue to use the existing `/api/favorites` endpoints. Start the backend normally to apply migration `0002` before serving the new frontend.
