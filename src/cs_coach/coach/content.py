"""Coaching content (ADR 0015): the metric registry, read from `cs_coach/content/*.toml`.

`content_version` is a hash of every content file, so it changes whenever advice can change and
nobody has to remember to bump it (ADR 0014, ADR 0025).
"""

from __future__ import annotations

import hashlib
import tomllib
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


class Content(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    version: str
    metrics: tuple[MetricDef, ...]

    @model_validator(mode="after")
    def _unique_ids(self) -> Content:
        ids = [m.id for m in self.metrics]
        dupes = sorted({i for i in ids if ids.count(i) > 1})
        if dupes:
            raise ValueError(f"metric ids used more than once: {', '.join(dupes)}")
        return self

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
    metrics_file = root / "metrics.toml"
    data = tomllib.loads(metrics_file.read_text(encoding="utf-8"))
    raw_metrics: object = data.get("metric", [])
    return Content.model_validate({"version": content_version(root), "metrics": raw_metrics})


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
