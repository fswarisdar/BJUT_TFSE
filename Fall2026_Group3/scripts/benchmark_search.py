"""Measure actual local HTTP catalogue search on a disposable synthetic database."""

import argparse
import io
import json
import math
import platform
import statistics
import sys
import tempfile
import threading
from contextlib import redirect_stderr
from datetime import datetime, timedelta, timezone
from pathlib import Path
from time import perf_counter
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ill_hub import ApplicationService  # noqa: E402
from ill_hub.db import transaction  # noqa: E402
from ill_hub.web import create_server  # noqa: E402


def benchmark(titles: int, samples: int, warmup: int = 5) -> dict:
    with tempfile.TemporaryDirectory(prefix="ill-search-benchmark-") as directory:
        db_path = Path(directory) / "benchmark.sqlite3"
        app = ApplicationService(db_path)
        app.create_initial_librarian("benchmark", "benchmark-password")
        staff = app.login("benchmark", "benchmark-password")
        library = app.register_library(staff, "Benchmark Library")
        with transaction(db_path) as db:
            for index in range(titles):
                title_id = db.execute(
                    "INSERT INTO book_titles (title, author) VALUES (?, ?)",
                    (f"Benchmark Title {index:05}", "Synthetic Author"),
                ).lastrowid
                db.execute(
                    """INSERT INTO book_copies
                       (title_id, owner_library_id, current_library_id, available)
                       VALUES (?, ?, ?, 1)""", (title_id, library.id, library.id),
                )
        with redirect_stderr(io.StringIO()), create_server(db_path, port=0) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            origin = f"http://127.0.0.1:{server.server_port}"
            try:
                login = Request(origin + "/api/login", data=json.dumps({
                    "username": "benchmark", "password": "benchmark-password",
                }).encode(), headers={"Content-Type": "application/json", "X-ILL-Request": "1"})
                with urlopen(login, timeout=10) as response:
                    cookie = response.headers["Set-Cookie"].split(";", 1)[0]
                durations = []
                for index in range(warmup + samples):
                    request = Request(origin + "/api/catalog?q=Benchmark", headers={"Cookie": cookie})
                    start = perf_counter()
                    with urlopen(request, timeout=10) as response:
                        data = json.loads(response.read())
                    elapsed_ms = (perf_counter() - start) * 1000
                    if len(data["hits"]) != titles:
                        raise RuntimeError("Benchmark result count differs from fixture size")
                    if index >= warmup:
                        durations.append(elapsed_ms)
            finally:
                server.shutdown()
                thread.join(timeout=10)
    p95 = sorted(durations)[math.ceil(len(durations) * .95) - 1]
    return {
        "measured_at": datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds"),
        "platform": platform.system() + " " + platform.machine(),
        "python": platform.python_version(),
        "titles": titles, "copies": titles, "samples": samples, "warmup": warmup,
        "endpoint": "GET /api/catalog?q=Benchmark",
        "result_count_per_request": titles,
        "scope": "local HTTP request, database search, JSON response and client JSON decoding",
        "median_ms": round(statistics.median(durations), 3),
        "p95_ms": round(p95, 3), "max_ms": round(max(durations), 3),
        "target_p95_ms": 2000,
        "target_met": p95 <= 2000,
    }


def main():
    parser = argparse.ArgumentParser(description="Benchmark synthetic local HTTP catalogue search")
    parser.add_argument("--titles", type=int, default=1000)
    parser.add_argument("--samples", type=int, default=40)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.titles < 1 or args.samples < 1:
        parser.error("titles and samples must be positive")
    result = benchmark(args.titles, args.samples)
    rendered = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    print(rendered, end="")


if __name__ == "__main__":
    main()
