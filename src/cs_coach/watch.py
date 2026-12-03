"""Watch mode (roadmap 4.1, ADR 0004): read new demos once they've finished downloading, and
show the debrief once the downloads stop.

`Watcher` only decides; the CLI polls the folders, reads demos and prints. Time here is the
time since watching started and only decides *when* to run the pipeline, never what it says
(ADR 0014).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

from cs_coach.ingest.files import DemoFile

POLL_S = 5.0  # how often to look at the demo folders
SETTLE_S = 10.0  # a new demo must stay the same size this long before it's read (download done)
QUIET_S = 60.0  # show the debrief once no new demo has been read for this long

type Signature = tuple[int, int]  # (size in bytes, modification time in ns)


class Action(Enum):
    WAIT = "wait"
    INGEST = "ingest"  # every new or changed demo has finished downloading
    DEBRIEF = "debrief"  # new demos were read and nothing else has turned up since


def _sig(d: DemoFile) -> Signature:
    return (d.size_bytes, d.mtime_ns)


@dataclass
class Watcher:
    known: dict[Path, Signature]
    settle_s: float = SETTLE_S
    quiet_s: float = QUIET_S
    _pending: dict[Path, tuple[Signature, float]] = field(
        default_factory=dict[Path, tuple[Signature, float]]
    )
    _read_at: float | None = None  # when new demos were last read, until the debrief is shown

    @classmethod
    def from_demos(
        cls, demos: list[DemoFile], *, settle_s: float = SETTLE_S, quiet_s: float = QUIET_S
    ) -> Watcher:
        return cls({d.path: _sig(d) for d in demos}, settle_s=settle_s, quiet_s=quiet_s)

    def step(self, demos: list[DemoFile], now: float) -> Action:
        """What to do, given the demos in the folders right now."""
        current = {d.path: _sig(d) for d in demos}
        for path, sig in current.items():
            if self.known.get(path) == sig:
                self._pending.pop(path, None)
            elif path not in self._pending or self._pending[path][0] != sig:
                self._pending[path] = (sig, now)  # new, or still growing: restart its clock
        for path in self._pending.keys() - current.keys():
            del self._pending[path]  # gone before it was read

        if self._pending:
            settled = all(now - since >= self.settle_s for _, since in self._pending.values())
            return Action.INGEST if settled else Action.WAIT
        if self._read_at is not None and now - self._read_at >= self.quiet_s:
            self._read_at = None
            return Action.DEBRIEF
        return Action.WAIT

    def ingested(self, demos: list[DemoFile], now: float, *, anything_new: bool) -> None:
        """Record that `demos` (as last seen by `step`) have been read."""
        self.known.update({d.path: _sig(d) for d in demos})
        self._pending.clear()
        if anything_new:
            self._read_at = now
