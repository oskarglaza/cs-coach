from __future__ import annotations

from pathlib import Path

from cs_coach.ingest.files import DemoFile
from cs_coach.watch import Action, Watcher

A = Path("replays/a.dem")
B = Path("replays/b.dem")


def demo(path: Path, size: int, mtime: int = 1) -> DemoFile:
    return DemoFile(path=path, size_bytes=size, mtime_ns=mtime)


def watcher(*known: DemoFile) -> Watcher:
    return Watcher.from_demos(list(known), settle_s=10, quiet_s=60)


def test_nothing_new_means_nothing_to_do() -> None:
    w = watcher(demo(A, 100))
    assert w.step([demo(A, 100)], now=0) is Action.WAIT
    assert w.step([demo(A, 100)], now=1000) is Action.WAIT


def test_a_new_demo_is_read_once_it_stops_growing() -> None:
    w = watcher()
    assert w.step([demo(B, 10, 1)], now=0) is Action.WAIT
    assert w.step([demo(B, 50, 2)], now=8) is Action.WAIT  # still downloading
    assert w.step([demo(B, 90, 3)], now=16) is Action.WAIT
    assert w.step([demo(B, 90, 3)], now=25) is Action.WAIT  # 9 s unchanged
    assert w.step([demo(B, 90, 3)], now=26) is Action.INGEST


def test_the_debrief_waits_until_the_downloads_stop() -> None:
    w = watcher()
    w.step([demo(A, 100)], now=0)
    assert w.step([demo(A, 100)], now=10) is Action.INGEST
    w.ingested([demo(A, 100)], now=12, anything_new=True)
    assert w.step([demo(A, 100)], now=40) is Action.WAIT
    # A second demo arrives before the quiet time is up: no debrief in between.
    assert w.step([demo(A, 100), demo(B, 80)], now=50) is Action.WAIT
    assert w.step([demo(A, 100), demo(B, 80)], now=59) is Action.WAIT  # B still settling
    assert w.step([demo(A, 100), demo(B, 80)], now=60) is Action.INGEST
    w.ingested([demo(A, 100), demo(B, 80)], now=75, anything_new=True)
    assert w.step([demo(A, 100), demo(B, 80)], now=134) is Action.WAIT
    assert w.step([demo(A, 100), demo(B, 80)], now=135) is Action.DEBRIEF
    # Shown once.
    assert w.step([demo(A, 100), demo(B, 80)], now=500) is Action.WAIT


def test_nothing_new_read_means_no_debrief() -> None:
    w = watcher()
    w.step([demo(A, 100)], now=0)
    assert w.step([demo(A, 100)], now=10) is Action.INGEST
    w.ingested([demo(A, 100)], now=11, anything_new=False)  # e.g. not a Premier match
    assert w.step([demo(A, 100)], now=1000) is Action.WAIT


def test_a_changed_demo_is_read_again() -> None:
    w = watcher(demo(A, 100, 1))
    assert w.step([demo(A, 120, 2)], now=0) is Action.WAIT
    assert w.step([demo(A, 120, 2)], now=10) is Action.INGEST


def test_a_demo_that_vanishes_before_settling_is_forgotten() -> None:
    w = watcher()
    w.step([demo(B, 10)], now=0)
    assert w.step([], now=5) is Action.WAIT
    assert w.step([], now=100) is Action.WAIT
