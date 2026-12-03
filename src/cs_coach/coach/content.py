"""Coaching content (ADR 0015): metrics, drills, tips and impact weights, from
`cs_coach/content/`.

`content_version` is a hash of every content file, so it changes whenever advice can change and
nobody has to remember to bump it (ADR 0014, ADR 0025).
"""

from __future__ import annotations

import hashlib
import tomllib
from bisect import bisect_right
from functools import cache
from importlib.resources import files
from importlib.resources.abc import Traversable
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

CONTENT_SUFFIXES = (".toml", ".j2")


class MetricDef(BaseModel):
    """One metric the coach can advise on. See the header of metrics.toml."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    name: str
    unit: str
    kind: Literal["rate", "continuous"]
    direction: Literal["higher", "lower"]
    numerator: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    denominator: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    breakdowns: tuple[Literal["side", "map"], ...] = ()
    drills: tuple[str, ...] = ()
    tips: tuple[str, ...] = ()
    evidence: str | None = Field(default=None, pattern=r"^[a-z][a-z0-9_]*$")
    evidence_note: str = ""
    beginner: str
    advanced: str

    @model_validator(mode="after")
    def _check_columns(self) -> MetricDef:
        if self.kind == "rate" and not (
            self.numerator.startswith("n_") and self.denominator.startswith("n_")
        ):
            raise ValueError(f"{self.id}: a rate's numerator and denominator must be n_* counts")
        if self.kind == "continuous" and self.denominator != "n_rounds":
            raise ValueError(f"{self.id}: a continuous metric is per round (denominator n_rounds)")
        return self


class Drill(BaseModel):
    """Practice: something the player sits down and does for a while (ADR 0027)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    name: str
    minutes: int = Field(ge=1)
    where: str
    steps: str


class Tip(BaseModel):
    """Advice to absorb and apply in normal matches, with no practice time (ADR 0027)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    name: str
    text: str


class Impact(BaseModel):
    """Hand-set weights for one metric, one per rating band (ADR 0012)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    metric: str
    weights: tuple[float, ...]
    rationale: str
    source: str = ""

    @model_validator(mode="after")
    def _in_range(self) -> Impact:
        if not all(0 <= w <= 1 for w in self.weights):
            raise ValueError(f"{self.metric}: impact weights must be between 0 and 1")
        return self


class Content(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    version: str
    metrics: tuple[MetricDef, ...]
    drills: tuple[Drill, ...] = ()
    tips: tuple[Tip, ...] = ()
    band_starts: tuple[int, ...] = (0,)
    impact: tuple[Impact, ...] = ()

    @model_validator(mode="after")
    def _consistent(self) -> Content:
        for kind, ids in (
            ("metric", [m.id for m in self.metrics]),
            ("drill", [d.id for d in self.drills]),
            ("tip", [t.id for t in self.tips]),
            ("impact", [i.metric for i in self.impact]),
        ):
            dupes = sorted({i for i in ids if ids.count(i) > 1})
            if dupes:
                raise ValueError(f"{kind} ids used more than once: {', '.join(dupes)}")
        if not self.band_starts or list(self.band_starts) != sorted(set(self.band_starts)):
            raise ValueError("band_starts must be increasing")
        drill_ids = {d.id for d in self.drills}
        tip_ids = {t.id for t in self.tips}
        metric_ids = {m.id for m in self.metrics}
        for m in self.metrics:
            for kind, links, known in (("drills", m.drills, drill_ids), ("tips", m.tips, tip_ids)):
                missing = [x for x in links if x not in known]
                if missing:
                    raise ValueError(f"{m.id} links to unknown {kind}: {', '.join(missing)}")
        for i in self.impact:
            if i.metric not in metric_ids:
                raise ValueError(f"impact for unknown metric {i.metric}")
            if len(i.weights) != len(self.band_starts):
                raise ValueError(f"{i.metric}: one impact weight per band is needed")
        return self

    def drill(self, drill_id: str) -> Drill:
        for d in self.drills:
            if d.id == drill_id:
                return d
        raise KeyError(drill_id)

    def tip(self, tip_id: str) -> Tip:
        for t in self.tips:
            if t.id == tip_id:
                return t
        raise KeyError(tip_id)

    def impact_weight(self, metric_id: str, rating: float) -> float:
        """The metric's impact at this rating: the weight of the last band starting at or below
        it, or of the first band for ratings below every start. A metric with no weights has
        impact 0."""
        for i in self.impact:
            if i.metric == metric_id:
                return i.weights[max(bisect_right(self.band_starts, rating) - 1, 0)]
        return 0.0

    def metric(self, metric_id: str) -> MetricDef:
        for m in self.metrics:
            if m.id == metric_id:
                return m
        raise KeyError(metric_id)


def content_root() -> Traversable:
    return files("cs_coach") / "content"


@cache
def load_content() -> Content:
    """The packaged content. Cached: it can't change while the program runs."""
    return read_content(content_root())


def read_content(root: Traversable) -> Content:
    metrics = _toml(root / "metrics.toml")
    drills = _toml(root / "drills.toml")
    tips = _toml(root / "tips.toml")
    impact = _toml(root / "impact.toml")
    return Content.model_validate(
        {
            "version": content_version(root),
            "metrics": metrics.get("metric", []),
            "drills": drills.get("drill", []),
            "tips": tips.get("tip", []),
            "band_starts": impact.get("band_starts", [0]),
            "impact": impact.get("impact", []),
        }
    )


def _toml(file: Traversable) -> dict[str, object]:
    if not file.is_file():
        return {}
    return tomllib.loads(file.read_text(encoding="utf-8"))


def content_version(root: Traversable) -> str:
    """First 12 hex digits of a SHA-256 over every content file's name and bytes, in name order."""
    h = hashlib.sha256()
    for name, file in sorted(_content_files(root, ""), key=lambda p: p[0]):
        h.update(name.encode("utf-8"))
        h.update(b"\0")
        # Normalise line endings so a Windows checkout gives the same version (ADR 0001).
        h.update(file.read_bytes().replace(b"\r\n", b"\n"))
        h.update(b"\0")
    return h.hexdigest()[:12]


def _content_files(root: Traversable, prefix: str) -> list[tuple[str, Traversable]]:
    out: list[tuple[str, Traversable]] = []
    for child in root.iterdir():
        name = f"{prefix}{child.name}"
        if child.is_dir():
            out.extend(_content_files(child, f"{name}/"))
        elif child.name.endswith(CONTENT_SUFFIXES):
            out.append((name, child))
    return out
