# Scholarly Insight

Discover arXiv papers, organize your reading, and follow new research.

## Architecture

![Scholarly Insight system architecture](docs/architecture.png)

The React + Vite frontend can consume the Flask JSON API. The backend retrieves metadata and links from arXiv, verifies Firebase Authentication ID tokens, and stores application data in SQLite or PostgreSQL. Searches, paper lookups, and scheduled subscription checks share an arXiv request coordinator. Full papers open on arXiv.

## Project status

| Area | Status |
| --- | --- |
| Paper discovery | The backend supports keyword search, author/category/submission-date filters, sorting, pagination, and versioned paper details. |
| Search reliability | Bounded caching, request coalescing, upstream pacing, queue admission, and request deadlines are implemented. |
| Personal workspace | Firebase identity, editable display names, persistent favorites, and reading history are implemented. |
| Subscriptions | Topic or category subscriptions run daily checks and create deduplicated in-app alerts. Users can pause subscriptions and manage unread alerts. |
| Discussions | Each paper supports public reading and signed-in comments, one level of replies, and owner editing and deletion. |
| Frontend | React + Vite client covers search, paper details, Firebase sign-in, library, subscriptions, notifications, and discussions. See the frontend guide for setup and validation. |
| Hosting | The backend can run on a single threaded WSGI instance. Public hosting requires configured Firebase Authentication and persistent database storage. |

## Run locally

Run from the repository root with Python 3.12. If you already use the project's Conda environment, activate `scholar` first.

```bash
python -m pip install -r requirements.txt
python -m backend.app
```

The backend defaults to `http://127.0.0.1:8000`. Startup applies database migrations and starts subscription checks. A search is available at `/api/search?q=transformer&page=1`.

Start the frontend in another terminal with Node.js 22.12 or newer:

```bash
cd frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173`. See the [frontend guide](frontend/README.md) for local accounts, tests, and production configuration.

To use local accounts, start the Firebase Auth Emulator in a second terminal. It accepts a demo project ID without a Firebase account or cloud project.

```bash
npx --yes firebase-tools@15.37.0 emulators:start --only auth --project demo-scholarly-insight
```

Start the backend with `FIREBASE_AUTH_EMULATOR_HOST=127.0.0.1:9099 python -m backend.app`. See the [backend guide](backend/README.md) for frontend setup, the API reference, tests, and production configuration.

## Repository layout

| Location | Responsibility |
| --- | --- |
| `backend/app.py` and `backend/__init__.py` | WSGI entry point, app factory, and shared dependencies |
| `backend/api/` | HTTP endpoints, input validation, and error responses |
| `backend/clients/` and `backend/services/` | arXiv queries, parsing, caching, and request coordination |
| `backend/auth.py` | Firebase ID token verification |
| `backend/persistence/` | Database schema and Alembic migrations |
| `backend/jobs/` | Scheduled subscription checks |
| `backend/tests/` | Offline API, persistence, and concurrency verification |
| `frontend/` | Frontend integration workspace |
| `docs/` and `report/` | Architecture diagram and project reports |

## Development conventions

- Write project code, comments, documentation, interface text, and Git messages in English. Preserve source names and metadata as provided.
- Maintain Python dependencies in `requirements.txt`. Keep credentials, environment files, and runtime data outside Git.
- Run the affected offline tests before handing off changes. Use the Firebase emulator for local integration and a small number of real arXiv requests for connectivity checks.
- Do not commit or push agent-assisted changes without an explicit request. One request for a commit authorizes one commit with an English message.
