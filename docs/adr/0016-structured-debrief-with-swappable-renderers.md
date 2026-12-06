# 0016. Structured debrief with swappable renderers

- Status: Amended (2026-12-06: the profile is the home view; the GUI is a local web app)
- Handover ref: D16
- Date: 2026-12-02

## Context

The same advice should reach the terminal now and a double-clickable HTML file later. Evidence.dev needs Node, which 0002 rules out.

## Decision

The coach returns a typed `Debrief` object (Pydantic, JSON-serialisable). Renderers: terminal via Rich (MVP); a static self-contained HTML file later (Phase 5). Any later interactive UI must run on the user's machine and respect 0002.

## Consequences

- Rendering is tested separately from coaching logic.

## Revisit if

Users need interactivity a static file can't give.

## Amendment (2026-12-06, the profile is the home view)

The typed object is now `Profile` (`coach/profile.py`), and it holds the latest session as one of its parts. The terminal has two renderers over it: the profile (the home view) and the session view. See ADR 0031.

## Amendment (2026-12-06, the GUI is a local web app)

The planned static HTML file becomes a local web app (ADR 0032): the same objects rendered by Jinja2 templates and served on `127.0.0.1` while the app is open. The "revisit if" above was met: live updates and clicking through matches and rounds need more than a static file.
