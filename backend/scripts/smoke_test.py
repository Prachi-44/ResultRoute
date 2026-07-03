"""Smoke test for nodes and the TCP load balancer.

This starts all backend nodes plus the load balancer, sends a few requests, and
then terminates the child processes. It does not start FastAPI or the frontend.
"""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from config import LOAD_BALANCER_HOST, LOAD_BALANCER_PORT  # noqa: E402
from protocol import recv_json, send_json  # noqa: E402

import socket  # noqa: E402


def lb_request(action: str, payload: dict[str, str] | None = None) -> dict:
    with socket.create_connection((LOAD_BALANCER_HOST, LOAD_BALANCER_PORT), timeout=5) as sock:
        send_json(sock, {"action": action, "payload": payload or {}})
        return recv_json(sock)


def main() -> None:
    processes: list[subprocess.Popen] = []
    try:
        for server_id in ["server1", "server2", "server3"]:
            processes.append(
                subprocess.Popen(
                    [sys.executable, str(ROOT / "nodes" / "node_server.py"), "--server-id", server_id],
                    cwd=ROOT,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            )

        processes.append(
            subprocess.Popen(
                [sys.executable, str(ROOT / "load_balancer.py"), "--algorithm", "ml_predictive"],
                cwd=ROOT,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        )

        time.sleep(3)
        print(lb_request("LOGIN", {"username": "aarav", "password": "pass123"}))
        print(lb_request("RESULT", {"roll_no": "231001", "semester": "3"}))
        print(lb_request("METRICS"))
    finally:
        for process in processes:
            process.terminate()
        for process in processes:
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()


if __name__ == "__main__":
    main()
