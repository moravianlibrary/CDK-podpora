# Podpora ČDK

Support site of the Czech Digital Library: help pages, contact forms and service status.

| Folder | What | Port |
| --- | --- | --- |
| `frontend/` | Vue 3 + Vite site, served by nginx | 8080 |
| `forms/` | FastAPI: form submissions, editable content | 8000 |
| `status/` | FastAPI + Playwright: service monitoring | 8000 |

Each folder builds into its own container (`Containerfile`). Only the frontend is exposed; its nginx proxies `/api/forms/` and `/api/status/` to the backends.

## Run

```sh
cp .env.example .env   # optional, everything has a default
docker compose up --build
```

The site runs on http://127.0.0.1:8090.

## Configuration

- `.env.example`: settings for docker compose.
- `status/.env.example`: monitoring tuning (copy to `status/.env`).
- `forms/settings.py`, `status/settings.py`: every environment variable of the backends, with defaults.
- `status/config/libraries.json`: monitored libraries.

The frontend is built for the path in `VITE_BASE_PATH` (image default `/podpora/`, docker compose default `/`); the proxy in front of it must strip that prefix.

## Development

```sh
cd frontend
npm install
FORMS_API_TARGET=http://127.0.0.1:8000 STATUS_API_TARGET=http://127.0.0.1:8001 npm run dev
```

Checks (the same ones CI runs):

```sh
cd frontend && npm run lint && npm test && npm run build
cd forms  && pip install -r requirements-dev.txt && python -m pytest
cd status && pip install -r requirements-dev.txt && python -m pytest
```

## Admin login

Admin pages use the ČDK (Kramerius) login: the site must run on the same origin as the ČDK client, and the account needs a role from `ADMIN_ROLES`. Both backends verify the token against `KRAMERIUS_API_URL`.

To test admin locally without a ČDK account, start the stack with a mock login API (dev only):

```sh
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --build
```

Then in the browser console:

```js
localStorage.auth_tokens = JSON.stringify({ accessToken: 'dev-admin' }); location = '/admin'
```

`dev-admin` is an admin, `dev-user` a logged-in user without admin rights.

## Deployment

- `frontend`: set `FORMS_UPSTREAM` and `STATUS_UPSTREAM` to the backend addresses. Health check: `GET /healthz`.
- `forms`: persistent volume on `/data` (SQLite). Set `TRUSTED_PROXY_HOPS` to the number of proxies that append to `X-Forwarded-For` (frontend nginx = 1, plus an ingress = 2). Health check: `GET /health`.
- `status`: persistent volume on `/data`, at least 1 GiB of `/dev/shm` for Chromium. Health check: `GET /api/health`.
- Containers do not run as root: frontend uid 101, backends uid 10001 (the volumes must be writable by it).
- Run one replica of each backend; both keep state in local files.
