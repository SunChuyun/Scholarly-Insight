# Scholarly Insight frontend

React, TypeScript, and Vite client for the existing Flask API. UI copy and source comments are in English.

## Start the application

Use Node.js 22.12 or newer. From the repository root, keep the backend running in one terminal:

```bash
python -m backend.app
```

In another terminal:

```bash
cd frontend
npm install
npm run dev
```

Open http://127.0.0.1:5173. Public search, paper details, and reading discussions work without Firebase configuration. The Vite development server forwards `/api` requests to `http://127.0.0.1:8000`.

### Local accounts

1. Copy `frontend/.env.example` to `frontend/.env.local`.
2. From the repository root, run the Auth Emulator:

   ```bash
   npx --yes firebase-tools@15.37.0 emulators:start --only auth --project demo-scholarly-insight
   ```

3. Restart the backend with emulator authentication enabled:

   ```bash
   FIREBASE_AUTH_EMULATOR_HOST=127.0.0.1:9099 python -m backend.app
   ```

4. Restart Vite after changing environment variables. Use **Sign in → Create an account** to create a local test account.

The frontend and backend must use the same Firebase project. Emulator accounts are separate from production accounts. Password reset links in emulator mode are printed in the emulator terminal rather than delivered by email. The frontend only enables the emulator in Vite development mode.

## Pages and source layout

- `/search`: explicit-submit search, URL-backed filters, sorting, and pagination.
- `/paper?id=…`: versioned/legacy paper IDs, full abstract, original/PDF links, favorites, history, and one-level discussions.
- `/sign-in`: email/password sign-in, registration, and password reset.
- `/account`: editable application display name and sign-out.
- `/library`: favorites and history, individual removal, and confirmed history clearing.
- `/subscriptions`: keyword/category follows, pause/resume, and confirmed deletion.
- `/notifications`: all/unread filters, read/unread toggles, unread count, and mark-all-read.

`src/api/` owns transport and request lifecycle, `src/auth/` owns Firebase identity, `src/components/` owns shared UI, and `src/pages/` owns routes. API types live in `src/types.ts`; visual tokens and responsive styles live in `src/styles.css`.

Requests are aborted on navigation and stale results are ignored. Identity changes remount user-scoped state. Read requests may refresh a rejected token once; mutations are never automatically replayed. Retry controls honor `Retry-After`. A deleted comment keeps its thread, and replies cannot be nested beyond one level. Search sends no requests while typing. Notifications refresh every minute while visible and when the window regains focus.

## Verify

```bash
npm test
npm run build
```

The tests cover request error contracts, empty deletes, token refresh versus mutation retry, search submission and sorting, legacy identifiers, redirect validation, stale responses, and retry cooldowns.

Component tests also exercise paper saving, history recording and confirmed clearing, comment creation/editing, subscription management, notification updates, and clearing private state when the account changes.

### Optional local integration check

With the Firebase Auth Emulator running, start a separate backend from the repository root using a disposable database:

```bash
FIREBASE_AUTH_EMULATOR_HOST=127.0.0.1:9099 PORT=8001 \
  DATABASE_URL=sqlite:////tmp/scholarly-frontend-integration.sqlite3 python -m backend.app
```

Then run `npm run test:integration` from `frontend/`. This uses the Firebase Web SDK to create temporary emulator accounts, exercises the real Flask endpoints, checks cross-account isolation, and removes the temporary authentication accounts. It makes a real arXiv paper lookup; network connectivity is required. Use only the disposable database for this check: deleted discussions and account records remain in that database. Stop the test backend and emulator when finished.

For manual integration, search for a paper, change filters and sort, reload the URL, open the paper, create an emulator account, save the paper, confirm it in Favorites and History, add/edit/reply/delete a comment, add/pause/resume/remove a subscription, and sign out. Switch accounts to verify private data is cleared. Notifications require subsequent scheduled checks after an initial subscription baseline; a new follow does not immediately produce historical alerts.

## Production

Set `VITE_USE_AUTH_EMULATOR=false` and the real Firebase web app configuration, then build. Enable Email/Password authentication and configure authorized domains in Firebase. Never put service-account keys or server credentials in a `VITE_` variable: these values are public in the browser bundle.

Serve `dist/` with a single-page app fallback to `index.html` for routes such as `/paper` and `/library`. Route `/api` to the Flask backend, or set `VITE_API_BASE_URL` to its HTTPS origin before building and configure the backend's `SCHOLARLY_CORS_ORIGINS`. Vite's proxy is development-only. A backend that is configured only for the local emulator cannot authenticate production Firebase users.

Fonts are loaded from Google Fonts with local system/Georgia fallbacks. No paper metadata is sent to that font provider. The frontend does not create synthetic search results or store private research data in browser storage; Firebase handles its own authentication persistence.

Reference: [backend integration guide](../backend/README.md), [Vite guide](https://vite.dev/guide/), [Firebase Web Authentication](https://firebase.google.com/docs/auth/web/start), [React Router](https://reactrouter.com/start/declarative/installation).

### Paper interaction controls

Search cards, library/notification cards, and paper details show Like, Save, and Comments controls with public totals. Guests may open the discussion; liking, saving, and posting require sign-in. Comments opens an inline discussion on cards. Counts refresh after local interactions, on window focus, and every minute while the page is visible. Counts come from this application's database, not arXiv-wide usage metrics. The backend must include migration `0002` and `/api/engagement` and `/api/likes`.
