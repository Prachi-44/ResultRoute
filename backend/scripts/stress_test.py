"""Simple stress tester for the HTTP API and load balancer."""

from __future__ import annotations

import argparse
import concurrent.futures
import random
import time
from typing import Any

import requests

API_BASE = "http://127.0.0.1:8000"
ROLLS = ["231001", "231002", "231003", "231004", "231005", "231006", "231007", "231008"]
SEMESTERS = ["3", "4", "5", "6"]


def one_request(index: int) -> dict[str, Any]:
    started = time.perf_counter()
    if index % 3 == 0:
        payload = {"username": "aarav", "password": "pass123"}
        endpoint = "/api/login"
    elif index % 3 == 1:
        payload = {
            "student_name": "Stress User",
            "roll_no": random.choice(ROLLS),
            "subject": "Computer Networks",
            "exam_name": "Winter 2026",
            "center": "Mumbai-A",
        }
        endpoint = "/api/exam-form"
    else:
        payload = {"roll_no": random.choice(ROLLS), "semester": random.choice(SEMESTERS)}
        endpoint = "/api/result"

    try:
        response = requests.post(f"{API_BASE}{endpoint}", json=payload, timeout=8)
        data = response.json()
        return {
            "ok": data.get("ok", False),
            "status": response.status_code,
            "endpoint": endpoint,
            "server": data.get("handled_by") or data.get("server"),
            "ms": round((time.perf_counter() - started) * 1000, 2),
        }
    except Exception as exc:
        return {"ok": False, "endpoint": endpoint, "server": None, "ms": 0, "error": str(exc)}


def main() -> None:
    parser = argparse.ArgumentParser(description="Stress test the distributed exam system")
    parser.add_argument("--requests", type=int, default=60)
    parser.add_argument("--concurrency", type=int, default=12)
    args = parser.parse_args()

    started = time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        results = list(pool.map(one_request, range(args.requests)))

    elapsed = round(time.perf_counter() - started, 2)
    ok_count = sum(1 for item in results if item["ok"])
    by_server: dict[str, int] = {}
    for item in results:
        by_server[item.get("server") or "none"] = by_server.get(item.get("server") or "none", 0) + 1

    print(f"Completed {args.requests} requests in {elapsed}s")
    print(f"Success: {ok_count}/{args.requests}")
    print(f"Server distribution: {by_server}")


if __name__ == "__main__":
    main()
