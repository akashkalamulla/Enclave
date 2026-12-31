# 01 · Docker stack and first page

## What it does

`docker compose up` starts all parts of Enclave on your PC. At `http://localhost:5173` you see the page with the approved menu and top bar. A card shows if the server behind it runs. There is no sign-in, no file and no cloud account yet.

## How it works

- **The logic in plain words**
  - Five parts run in their own containers: `web` (the page), `api` (the server), `postgres` (the database), `redis` (short notes) and `mailpit` (the test mailbox). The server starts only when the database and Redis are healthy.
  - Your browser knows only `localhost:5173`. Everything that starts with `/api` is passed on to the server. Cookies and passkeys need this one address later.
  - The card asks the server, waits 10 seconds, and asks again. After 3 seconds without an answer it gives up. So it notices after 13 seconds at most that the server is gone, and it recovers without a reload.
  - The same code is built a second time, small and strict, behind the web server Caddy (`enclave-check`, `http://localhost:8090`). A robot browser tests that build.
- **Data:** no tables yet. The database runs, but the server uses it from feature 2 on.
- **API:** `GET /api/v1/healthz`, public. It says "ok" or "not ok" and the version, never which part is broken. Later features add their checks in `create_app`.
- **Frontend:** `web/src/shell/` is the frame (`Shell`, `SideMenu`, `TopBar`, `ServerCard`, `useHealth`), `web/src/ui/` has small parts that know nothing about Enclave, and `web/src/styles/tokens.css` has every colour. All invented numbers are in `web/src/shell/sample-data.ts`.

## Security notes

| What could go wrong | What stops it |
| --- | --- |
| A file name, an email address or a token gets into the log | The log writes only the fields on its guest list (`SAFE_FIELDS` in `logs.py`). Free text and the texts of other libraries stay out. Of the web server only the fixed text is written, without its values. Caddy leaves out the whole request |
| An error shows something about the inside | A bug shows only a code like `E-7Q4K`. The log has the same code with its type and place. Wrong input is never repeated |
| The page loads or runs something foreign | The strict page rules (CSP and Trusted Types) of Caddy. The robot browser tests them |
| Something stays in the browser | ESLint refuses `localStorage`, `sessionStorage`, `indexedDB` and `caches`. The robot looks if they are really empty |
| Another device in your Wi-Fi opens Enclave | Every port is bound to `127.0.0.1`. `check_compose.py` tests it |
| A web page that you visit talks to the port inside your PC | In the real build, Caddy answers 421 to every other host name |
| Somebody breaks into the server or Caddy in the real build | No admin rights, no build tools, and nothing can be written except in `/tmp` and in Caddy's own temporary folders |

This feature writes no audit events and sends no alerts. They start with feature 4 and 5.

## How to test it by hand

1. `docker compose up`, then open `http://localhost:5173`. The card says "Running".
2. In a second window: `docker compose stop api`. After 13 seconds at most, the card says "No answer".
3. `docker compose start api`. It says "Running" again without a reload.
4. Change "Private cloud vault" in `web/src/shell/SideMenu.tsx` and save. The page shows it at once. Change it back.
5. Press Tab on the page. A teal ring shows where you are.
6. Open `http://localhost:8025`. The test mailbox is empty.

## Tests added

- **unit, server (36):** the health check with a part that says no, breaks or hangs; wrong settings; the shape of all errors; the error codes; the guest list of the log.
- **unit and component, page (35):** the menu and the top bar of the picture; the card in all its states; a server that hangs, breaks off or comes back; what the code checker refuses.
- **scripts (11):** missing secret files; the rules for the Compose files.
- **e2e, real build (3):** the page under the strict rules; accessibility, also in a narrow window; the answers and headers of the web server.

All commands are in `README.md` under "All checks".

## What is different from the spec

These were approved with the plan (its section 5):

- The card "Server" is not in the approved pictures. It goes away with feature 10.
- `web/src/shell/` is a new folder. It stands above the features.
- TypeScript 6 and not 7, `httpx2` and not `httpx`, and no package that is younger than 3 days.
- The admin password of the database has its own file, `secrets/postgres_password`.
- The server checks its secret files from feature 2 on, because it reads its first one there.
- The checks run on every push, not on pull requests too. The real build is tested on every push, not only before a release.
- Caddy speaks plain HTTP on port 8080. Tailscale does the HTTPS later.
- The page asks `/healthz` with a `fetch` that is written by hand. Feature 2 replaces it with the generated client. So there is no `npm run gen:api` yet.

Also not here yet: React Aria and MSW. No part of the page needs them so far.

## What is different from the plan

- **The log is stricter.** The plan keeps the text of `uvicorn.error`. But uvicorn writes the whole address of every WebSocket, with everything after the `?`. So only its fixed text is written, for example `Started server process [%d]`. A text with several lines is a traceback, and it becomes `library_message`.
- **uvicorn's own line for each request stays off.** The first version switched it on again by mistake. A test guards it now.
- **The place of a bug is never the middleware.** It catches every bug, so it would be the place of all of them.
- **The name of an unknown field is not repeated** in a 422 answer, because somebody typed it.
- **Caddy's log leaves out the request.** An error line would hold the whole address, and that can hold a token. Tried with and without the filter.
- **Caddy's temporary folders belong to its own user.** Without that it could not write into `/data`.
- **The four tones of the badge are in `web/src/ui/tones.ts`,** because `ui/` must not know anything about `shell/`.
- **ESLint refuses `caches` too.** The service worker needs an exception for the app shell later.
- **The robot tests accessibility under the full strict rules.** The exception `bypassCSP` was not needed.
- **`README.md` has one more line of help.** A container that was started while a secret file was missing makes Docker Desktop show the new file as a folder, for every container. `docker compose down` repairs it.

## Open questions or follow-ups

- GitHub has not run the checks yet. The first run there is also the first one on Linux.
- The menu entries, the search, the bell and the other buttons do nothing yet. Each one gets its function with its own feature.
- For feature 8: a bug inside a WebSocket gets no code yet, and the service worker needs its exception in ESLint. Both are in `docs/handover.md`.
