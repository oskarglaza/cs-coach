"""What to work on: priority = gap x impact (ADR 0012, ADR 0026).

The gap is how far the user stands below the middle of the reference, on the standing scale
(0-1, 1 = best): gap = max(0, 0.5 - standing). Using standing rather than raw units makes metrics
with different units comparable, and it is already shrunk, so a few bad matches don't dominate.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from cs_coach.coach.content import Content
from cs_coach.coach.estimate import Assessment, MetricEstimate


class Priority(BaseModel):
    model_config = ConfigDict(frozen=True)

    metric_id: str
    gap: float  # 0-0.5
    impact: float  # 0-1
    priority: float  # gap x impact


def gap(e: MetricEstimate) -> float:
    return 0.0 if e.standing is None else max(0.0, 0.5 - e.standing)


def prioritise(content: Content, assessment: Assessment) -> tuple[Priority, ...]:
    """Every estimated metric, highest priority first; ties go to the order in metrics.toml."""
    order = {m.id: i for i, m in enumerate(content.metrics)}
    out = [
        Priority(
            metric_id=e.metric_id,
            gap=gap(e),
            impact=(w := content.impact_weight(e.metric_id, assessment.centre)),
            priority=gap(e) * w,
        )
        for e in assessment.estimates
    ]
    return tuple(sorted(out, key=lambda p: (-p.priority, order[p.metric_id])))
