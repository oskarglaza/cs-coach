# 0000. Record architecture decisions

- Status: Accepted
- Date: 2026-12-03

## Context

Decisions from the planning session lived in `docs/handover.md` (D1–D20). They need a stable home that a reader, or Claude Code, can find and that changes in reviewable steps.

## Decision

Record each significant decision as a short Markdown ADR in `docs/adr/NNNN-title.md` with: status, date, context, decision, consequences, revisit-if. ADRs 0001–0020 correspond one-to-one to D1–D20. A change that affects a decision updates or supersedes its ADR in the same commit. Amendments are added as a dated section; a reversed decision is marked *Superseded by NNNN*.

## Consequences

- Decision history is in git next to the code it shaped.
- `docs/handover.md` now points here instead of holding the decision log.

## Revisit if

The number of ADRs makes the index hard to scan (consider a status table in `README.md` of this folder).
