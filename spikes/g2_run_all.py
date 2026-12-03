"""G2: run extract_spike.py on every demo in a folder (one subprocess each, for clean
peak-memory numbers) and measure .dem.zst compression. Reads demos, never modifies them.

Usage: uv run python spikes/g2_run_all.py <demo_folder> <out_dir> [zstd_level ...]
Writes <out_dir>/g2.jsonl.
"""

import json
import subprocess
import sys
import time
from pathlib import Path

import zstandard


class _Counter:
    def __init__(self) -> None:
        self.n = 0

    def write(self, b: bytes) -> int:
        self.n += len(b)
        return len(b)


def zst_size(path: Path, level: int) -> tuple[int, float]:
    t0 = time.perf_counter()
    sink = _Counter()
    cctx = zstandard.ZstdCompressor(level=level, threads=-1)
    with path.open("rb") as src:
        cctx.copy_stream(src, sink)
    return sink.n, time.perf_counter() - t0


folder, out = Path(sys.argv[1]), Path(sys.argv[2])
levels = [int(x) for x in sys.argv[3:]] or [3]
out.mkdir(parents=True, exist_ok=True)
with (out / "g2.jsonl").open("w", encoding="utf-8") as log:
    for demo in sorted(folder.glob("*.dem")):
        r = subprocess.run(
            [
                sys.executable,
                str(Path(__file__).with_name("extract_spike.py")),
                str(demo),
                str(out),
            ],
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        if r.returncode:
            rec = {"demo": demo.name, "error": r.stderr[-2000:]}
        else:
            rec = json.loads(r.stdout.strip().splitlines()[-1])
            for lvl in levels:
                n, s = zst_size(demo, lvl)
                rec[f"zst{lvl}_bytes"], rec[f"zst{lvl}_s"] = n, round(s, 2)
        log.write(json.dumps(rec) + "\n")
        log.flush()
        print(
            demo.name,
            rec.get("error", "")[:300]
            or f"parse {rec['parse_s']}s rss {rec['peak_rss_mb']}MB",
            flush=True,
        )
