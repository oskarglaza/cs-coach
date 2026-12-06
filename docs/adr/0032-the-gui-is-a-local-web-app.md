# 0032. The GUI is a local web app

- Status: Accepted
- Date: 2026-12-06
- Amends: 0002, 0016

## Context

The coach now gives enough actionable advice that the terminal is the weak point. End users are gamers on Windows who don't use a terminal, and the author wants a graphical interface (GUI) that shows much more visually than text can: rating over time, where each skill stands against players near your rating, round-by-round timelines.

ADR 0016 planned a static HTML file "later" and said to revisit "if users need interactivity a static file can't give". Options compared (install size measured on Linux, Python 3.12, on top of the current runtime of about 560 MB):

| Option | Added install | Outcome |
| --- | --- | --- |
| Generated static HTML page (Jinja2) | 0 MB | Fits every rule, but no live updates or actions |
| Local web app on the standard library's `http.server` | 0 MB | Chosen |
| pywebview (the same HTML in a native window) | 2 MB, plus GTK or Qt system packages on Linux | Not now |
| NiceGUI | 69 MB, about 40 packages | Not needed; ask-first tier of ADR 0002 |
| Streamlit | 95 MB | Dashboard-shaped; sends usage statistics unless switched off |
| Flet | 8 MB, then downloads its Flutter client on first run | Breaks the no-network rule |
| PySide6 (Qt) | 248 MB | A second UI codebase; heavy |
| Dear PyGui | 10 MB | Weak at paragraphs of advice |
| Textual | 4 MB | Still a terminal |

A local web app gives more than a static page at no extra install cost: the page updates by itself when new demos are read, the player can click through matches and rounds, and later settings and "read new demos now" can be buttons.

## Decision

- **The GUI is a web app served by cs-coach on the player's own computer** and shown in their usual browser. Plain `cs-coach` starts it: it reads new demos, serves the app, opens the browser (`webbrowser`, standard library) and keeps watching the replays folder while it runs (ADR 0004's watch mode, folded in). It stops when the player closes it (a Quit button in the app, or closing its window or terminal).
- **It runs only while open.** It is not installed as a system service and does not start with the computer. ADR 0002's "no background services" now reads: nothing runs unless the player started it, and it stops when they close it. An opt-in "start with Windows" can be decided later.
- **Stack, no new runtime dependencies:** `http.server.ThreadingHTTPServer` from the standard library, Jinja2 templates (pre-approved), plain CSS and a little plain JavaScript shipped inside the package. No JavaScript framework, no Node build step, no CDN and no web fonts from the internet: fonts, if any, ship with the package under an open licence. Charts are SVG drawn by the templates on the server.
- **Local only and safe by default.** It binds to `127.0.0.1` only, on a fixed default port with a fallback if taken (configurable). Requests that change anything (read demos now, quit) need a per-run token in the page and a matching `Host` header, so other websites can't trigger them.
- **Dark theme by default**, with a sports-broadcast feel rather than an office one: big numbers, team colours (blue for improving or won, orange for slipping or lost, which colour-blind players can tell apart), and pictures wherever a number has a shape.
- **Same objects, another renderer (ADR 0016).** Pages render the coach's typed output (`Profile`, and the match view of ADR 0033); no coaching logic lives in the web layer. Each page also has a JSON endpoint with the same object, which the tests use.
- **The terminal stays** for the author and for debugging (`cs-coach profile`, `cs-coach match`), rendering the same objects.
- **Pulled forward.** This replaces roadmap 5.3 (static HTML report) and is built now, in Phase 3, so the author uses it during the trial. The screen plan (site map) comes from the author; mock-ups so far are design explorations, not the spec.

## Consequences

- No change to install size or to the dependency rules' tiers.
- `render/` gains a web renderer (`render/web/`: server, templates, static files). Tests render pages from fixed objects and check they show the same items as the terminal views; an HTTP test runs the server on a free port.
- On Windows, binding to `127.0.0.1` alone is expected not to trigger a firewall prompt; checked when Windows returns to CI (roadmap 5.1).
- A local port is a new surface: kept small by the token and `127.0.0.1` binding, and by having no endpoint that reads or writes files outside the data directory.
- Deterministic output (ADR 0014) is unchanged: the pages show the same objects the terminal does.

## Revisit if

- Players want a window of its own rather than a browser tab: wrap the same pages with pywebview (Windows first).
- The hand-written JavaScript grows large enough that a small framework would be simpler.
