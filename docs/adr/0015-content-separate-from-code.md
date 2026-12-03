# 0015. Content separate from code

- Status: Accepted
- Handover ref: D15
- Date: 2026-12-02

## Context

Advice quality is iterated far more often than code, and friends could contribute drills without touching Python.

## Decision

Metric registry, explanations, drills, impact weights and debrief templates live in `src/cs_coach/content/` as TOML and Jinja2, versioned together as `content_version`. Each metric entry has: `id`, plain-language name, beginner and advanced explanations, `direction`, `unit`, `kind` (rate or continuous), numerator/denominator definitions, side/map breakdown support, and linked drill ids.

## Consequences

- Content changes are reviewable without reading code.

## Revisit if

Content needs logic that TOML can't express cleanly.
