# Podpora ČDK

The user support site of the Czech Digital Library (ČDK). It combines:

- **Help**: help topics, answers, forms and their admin
- **Service status**: monitoring of the ČDK portal and its source libraries

The repo contains three parts, each built into its own container:

| Folder | What |
| --- | --- |
| `frontend/` | Vue 3 + Vite site, served by nginx |
| `forms/` | FastAPI: form submissions and their admin |
| `status/` | FastAPI + Playwright: service monitoring and its admin |

## Layout

```
frontend/
  src/
    api/           calls to the backends and the ČDK API (statusApi, adminApi, cdk)
    components/    layout/ ui/ help/ status/ admin/ edit/
    composables/   shared state and behaviour (useCdkUser, useDocument, useServiceStatus, …)
    content/       curator-editable content: store, Markdown rendering, diff, topics
    data/          form definitions and library contacts
    i18n/          wording (cs.js, en.js)
    pages/         help/ status/ admin/
    router/        routes and the old addresses that redirect
    texts/         default help texts (Markdown, per language)
  tests/           unit tests (vitest)
  nginx/           site config and shared snippets
forms/             main.py, settings.py (every environment variable), app/, tests/
status/            main.py, settings.py (every environment variable), app/, config/, tests/
```

All components use Vue's Composition API with `<script setup>`; `npm run lint` fails on anything else. Imports across folders use the `@/` alias for `src/`.

## How users move through it

Topic → answer (help texts, availability sections, decision tree) → related links and contacts → form as the last resort.

The site doesn't ask users to pick a library. When the library matters, it is read from the document link:

| What | How |
| --- | --- |
| Source library and availability of a document | `uuid:` from the pasted link → `GET {CDK API}/search?q=pid:"uuid:…"` → `cdk.leader`, `cdk.licenses` |
| Logged-in user | Kramerius v3 `localStorage.auth_tokens` → `GET {CDK API}/user?sessionAttributes=true`. **Works only when the site runs on the same origin as the CDK client** (e.g. `ceskadigitalniknihovna.cz/podpora/`) |
| Document the user came from | Same-origin `document.referrer` (same condition as above) |
| Service status | `status` `GET /api/client/summary` (polled every 10 s, shared by every page) |

Forms are defined in `frontend/src/data/forms.js` and send the payload that `forms/` expects. When the user is logged in, name and e-mail are prefilled and can be edited.

## Routes

| Path | Page |
| --- | --- |
| `/` | Topics + one-line service status |
| `/pristup-k-dokumentu` | Access modes (Veřejné / Po přihlášení / V knihovně) |
| `/pouziti-casti-dokumentu` | Usage decision tree, contacts from the source library |
| `/hledam-konkretni-informaci` | Searching, research service |
| `/technicka-chyba` | Live status check, then e-mail contact |
| `/obsahova-chyba` | Content errors → form |
| `/dnnt` | SDNNT labels explained → forms |
| `/navrhnout-k-digitalizaci` | Digitisation requests |
| `/formular/:slug` | Forms (also `?name=` aliases from the markdown buttons) |
| `/stav`, `/stav/portal`, `/stav/:libraryId` | Service status and detail charts |
| `/admin` | Admin for ČDK administrators (see below) |

Old URLs redirect: `/mzk/...`, `/portal` and `/knihovna/:id` (see `frontend/src/router/legacyPaths.js`).

## API routing

nginx in the frontend container forwards only what the site uses. Everything else under `/api/` returns 404.

| Path | Method | Upstream |
| --- | --- | --- |
| `{base}api/forms/submit` | POST | `$FORMS_UPSTREAM/submit` |
| `{base}api/forms/content` | GET | `$FORMS_UPSTREAM/content` (published curator edits, public) |
| `{base}api/forms/submission-status/{id}` | GET | `$FORMS_UPSTREAM/submission-status/{id}` |
| `{base}api/forms/admin/*` | GET, POST | `$FORMS_UPSTREAM/admin/*` (login checked by `forms/`) |
| `{base}api/status/client/*` | GET | `$STATUS_UPSTREAM/api/client/*` |
| `{base}api/status/admin/*` | GET, POST, DELETE | `$STATUS_UPSTREAM/api/admin/*` (login checked by `status/`) |

Health checks for liveness and readiness probes: frontend `GET /healthz`, `forms` `GET /health` (also reads the database), `status` `GET /api/health`. The images define the same checks as `HEALTHCHECK`.

The frontend sends a Content-Security-Policy that only allows scripts shipped with the site (plus Google Analytics). The page shares its origin, and so the ČDK login token, with the ČDK client; if a new external script is ever needed, add it in `frontend/nginx/snippets/security-headers.conf`.

## Admin

There is no separate admin login. The page reuses the ČDK login:

1. The site runs on the ČDK origin, so it reads the Kramerius token from `localStorage.auth_tokens` (refreshing it the same way the ČDK client does).
2. It asks `{CDK API}/user` for the account's roles. With a role from `ADMIN_ROLES` (default `kramerius_admin,k4_admins`, the same roles Kramerius treats as admins), the header shows **Administrace**.
3. Every admin request sends the token. `forms/` and `status/` each check it again with `{KRAMERIUS_API_URL}/user` and accept it only with an admin role (results are cached for 60 s). The frontend check only hides or shows the page; the backends decide.

What admins can do:

- **Dotazy z formulářů**: unresolved submissions, mark as resolved (who and how)
- **Stav služby**: the notice shown on `/stav`, measure a library now, take new reference screenshots, view a reference screenshot, restart the monitoring browser, download daily logs

Submissions are stored in SQLite on the `forms` volume (`/data`) and posted to Slack when `SLACK_WEBHOOK_URL` is set.

The container serves the app at `/`, while the built pages expect to be published under `/podpora/`, so the ingress has to strip that prefix. A plain `docker build` of `frontend/Containerfile` produces this production image. To publish under another path, build with `--build-arg VITE_BASE_PATH=/other/` (or `/` for the root); `docker compose` builds for `/` unless `VITE_BASE_PATH` is set in `.env`.

## Editing content (curators)

Admins (the same roles as for Administrace) can change the site's texts without a developer. Logged in, they see a pencil button at the bottom right of the help pages and forms. It is not shown on `/stav` or `/admin`.

The pencil opens edit mode:

- **Help texts**: each text section has an *Upravit text* button that opens a visual editor (TipTap, loaded only for curators) with Czech and English tabs: bold, italic, headings, lists, links and *Tlačítko* (a button to a page or form). Changes show on the page as you type; *Obnovit výchozí* goes back to the shipped text. Edited sections are stored as HTML; the defaults in `frontend/src/texts/` stay Markdown.
- **Wording**: *Texty na stránce* lists the titles, labels and buttons on the current page, plus a search across all wording. Admin, editor and service status wording can't be edited.
- **Home page topics** (on `/`): rename, describe, reorder, hide, change icon and link (a page, a form, or an `https://` address), and add new ones.

Changes are a draft that only the curator sees, applied to the whole site as a live preview. *Náhled* hides the edit controls to show the page exactly as visitors will. Nothing is public until *Zveřejnit*. The draft is kept in the browser until it is published or discarded.

Every publish is a new version. **Administrace → Historie obsahu** lists them with author, time and note. *Zobrazit změny* shows what a version changed (word-level, deleted text struck through, added text highlighted), and any earlier version, or the defaults, can be published again. If two curators publish at the same time, the second one is told and their changes are kept on top of the newer version to check and publish again; nothing is overwritten.

How it is stored: `forms` keeps only the overrides (`content_versions` table in the same SQLite file as the submissions, so **back up the `forms` volume**). The texts in `frontend/src/texts/` and `frontend/src/i18n/` stay the defaults; an override wins over them. All Markdown is sanitized with DOMPurify before it is shown, because the page shares its origin (and the ČDK login token) with the ČDK client.

Not editable yet: form fields (they are also validated by `forms/app/validation.py`), images, and library contacts.

## Runtime configuration

Written into `config.js` at container start:

| Variable | Default |
| --- | --- |
| `VITE_CDK_API_URL` | `https://api.ceskadigitalniknihovna.cz/search/api/client/v7.0` |
| `VITE_CDK_CLIENT_URL` | `https://ceskadigitalniknihovna.cz` |
| `VITE_SUPPORT_EMAIL` | `info@ceskadigitalniknihovna.cz` |
| `VITE_GA_MEASUREMENT_ID` | empty (analytics off) |
| `VITE_ADMIN_ROLES` | `kramerius_admin,k4_admins` |
| `FORMS_UPSTREAM`, `STATUS_UPSTREAM` | `http://forms:8000`, `http://status:8000` |

The backends read their settings from the environment; each one's `settings.py` lists every variable with its default. For docker compose, copy `.env.example` to `.env` (and `status/.env.example` to `status/.env` for monitoring tuning).

## Development

```sh
cd frontend
npm install
FORMS_API_TARGET=http://127.0.0.1:8000 STATUS_API_TARGET=http://127.0.0.1:8001 npm run dev
```

Checks, the same ones CI runs (`.github/workflows/ci.yml`):

```sh
cd frontend && npm run lint && npm test && npm run build
cd forms  && pip install -r requirements-dev.txt && python -m pytest
cd status && pip install -r requirements-dev.txt && python -m pytest
```

Python dependencies are pinned in `requirements.txt`. To upgrade, change the versions there, run the tests and rebuild the images (`playwright` also decides the Chromium version in the `status` image).

The full stack (frontend, `forms/`, `status/`) on http://127.0.0.1:8090. Optional settings go in `.env` (see `.env.example`), monitoring tuning in `status/.env` (see `status/.env.example`):

```sh
docker compose up --build
```

### Testing admin locally

Without a real ČDK admin account, run the stack with a stand-in for the ČDK login API (`dev/kramerius-mock.conf`). It answers `/user` for fixed test tokens and passes everything else to the real ČDK API. **Dev only, never deploy it.**

```sh
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --build
```

Then in the browser console on http://127.0.0.1:8090:

```js
localStorage.auth_tokens = JSON.stringify({ accessToken: 'dev-admin' }); location = '/admin'
```

| Token | Acts as |
| --- | --- |
| `dev-admin` | Logged in with `kramerius_admin`: header shows Administrace, admin API allowed |
| `dev-user` | Logged in without an admin role: forms prefilled, admin API returns 403 |
| anything else | Invalid login: admin API returns 401 |

Log out with `localStorage.removeItem('auth_tokens')`. Run plain `docker compose up -d` to go back to the real ČDK API.

## Kubernetes

Three Deployments and Services in the same namespace as the CDK client:

| Service | Image | Port | Needs |
| --- | --- | --- | --- |
| `podpora-frontend` | `frontend/Containerfile` (built for `/podpora/` by default) | 8080 | `FORMS_UPSTREAM`, `STATUS_UPSTREAM` pointing at the two Services below |
| `forms` | `forms/Containerfile` | 8000 | PVC on `/data`, `SLACK_WEBHOOK_URL`, `TRUSTED_PROXY_HOPS=2` |
| `status` | `status/Containerfile` (sets `TZ=Europe/Prague`; keep it) | 8000 | PVC on `/data`, `config/libraries.json`, `/dev/shm` ≥ 1 GiB for Chromium, `ADMIN_TOKEN` unset, `WHITELISTED_IPS` empty |

`TRUSTED_PROXY_HOPS` is the number of proxies that add to `X-Forwarded-For` before a request reaches `forms`: ingress + frontend nginx = 2 (default 1, for docker compose). `forms` reads the client address from that position counted from the end, so a client can't get past the form rate limit by sending its own `X-Forwarded-For`. If the ingress is configured to replace the header rather than append to it, use 1.

Both backends also need `KRAMERIUS_API_URL` (the ČDK API, an in-cluster address is fine) and `KRAMERIUS_ADMIN_ROLES`, and must be able to reach that API.

No container runs as root: the frontend runs as uid 101 (nginx), both backends as uid 10001. Give the two PVCs to the backends with `securityContext.fsGroup: 10001` (or make them writable by uid 10001). The frontend writes only `config.js` at start, plus nginx's temporary files in `/tmp`.

Ingress: `ceskadigitalniknihovna.cz/podpora/` → `podpora-frontend:8080` with the `/podpora` prefix stripped. Only the frontend is exposed; the backends stay cluster-internal. Run one replica of each backend, because both keep state on local files.

## Library contacts

The decision tree's contacts come from the document's source library (`frontend/src/data/libraries.js`). To add a library's own licence or copy contact, add a `contacts` block to that library, as `mzk` has.
