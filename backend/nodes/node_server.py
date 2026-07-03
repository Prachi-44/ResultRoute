"""Distributed backend node.

Each node runs as an independent TCP service, owns one SQLite database, and
handles login, exam form submission, result lookup, and heartbeat requests.
"""

from __future__ import annotations

import argparse
import random
import socket
import sqlite3
import sys
import threading
import time
from contextlib import closing
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config import BACKEND_SERVERS
from protocol import recv_json, send_json


class BackendNode:
    def __init__(self, server_id: str, host: str, port: int, db_path: str) -> None:
        self.server_id = server_id
        self.host = host
        self.port = port
        self.db_path = db_path
        self.active_connections = 0
        self.total_requests = 0
        self.success_count = 0
        self.failure_count = 0
        self.lock = threading.Lock()

    def run(self) -> None:
        with closing(socket.socket(socket.AF_INET, socket.SOCK_STREAM)) as server:
            server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            server.bind((self.host, self.port))
            server.listen()
            print(f"{self.server_id} listening on {self.host}:{self.port}")

            while True:
                conn, addr = server.accept()
                thread = threading.Thread(target=self.handle_client, args=(conn, addr), daemon=True)
                thread.start()

    def handle_client(self, conn: socket.socket, _addr: tuple[str, int]) -> None:
        started = time.perf_counter()
        with conn:
            try:
                request = recv_json(conn)
                action = request.get("action")

                if action == "HEALTH":
                    send_json(conn, self.health_payload())
                    return

                with self.lock:
                    self.active_connections += 1
                    self.total_requests += 1

                # Delay makes balancing, latency, and failover easier to observe.
                time.sleep(random.uniform(0.12, 0.7))
                response = self.dispatch(request)
                response["server"] = self.server_id
                response["response_time_ms"] = round((time.perf_counter() - started) * 1000, 2)

                with self.lock:
                    if response.get("ok"):
                        self.success_count += 1
                    else:
                        self.failure_count += 1

                send_json(conn, response)
            except Exception as exc:
                with self.lock:
                    self.failure_count += 1
                send_json(
                    conn,
                    {
                        "ok": False,
                        "server": self.server_id,
                        "error": str(exc),
                        "response_time_ms": round((time.perf_counter() - started) * 1000, 2),
                    },
                )
            finally:
                with self.lock:
                    self.active_connections = max(0, self.active_connections - 1)

    def dispatch(self, request: dict[str, Any]) -> dict[str, Any]:
        action = request.get("action")
        payload = request.get("payload", {})

        if action == "LOGIN":
            return self.login(payload)
        if action == "EXAM_FORM":
            return self.exam_form(payload)
        if action == "RESULT":
            return self.result(payload)

        return {"ok": False, "error": f"Unsupported action: {action}"}

    def connect_db(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def login(self, payload: dict[str, Any]) -> dict[str, Any]:
        with self.connect_db() as conn:
            row = conn.execute(
                """
                SELECT roll_no, name, username, department
                FROM students
                WHERE username = ? AND password = ?
                """,
                (payload.get("username", ""), payload.get("password", "")),
            ).fetchone()

        if not row:
            return {"ok": False, "error": "Invalid username or password"}

        return {"ok": True, "student": dict(row)}

    def exam_form(self, payload: dict[str, Any]) -> dict[str, Any]:
        required = ["roll_no", "department", "exam_name", "center"]
        missing = [field for field in required if not payload.get(field)]
        if missing:
            return {"ok": False, "error": f"Missing fields: {', '.join(missing)}"}

        with self.connect_db() as conn:
            student = conn.execute(
                "SELECT roll_no FROM students WHERE roll_no = ?",
                (payload["roll_no"],),
            ).fetchone()
            if not student:
                return {"ok": False, "error": "Roll number was not found in this node"}

            cursor = conn.execute(
                """
                INSERT INTO exam_forms (roll_no, department, exam_name, center)
                VALUES (?, ?, ?, ?)
                """,
                (payload["roll_no"], payload["department"], payload["exam_name"], payload["center"]),
            )

        return {"ok": True, "message": "Exam form submitted", "form_id": cursor.lastrowid}

    def result(self, payload: dict[str, Any]) -> dict[str, Any]:
        with self.connect_db() as conn:
            row = conn.execute(
                """
                SELECT r.*, s.department, s.name AS student_name, s.center
                FROM results r
                JOIN students s ON r.roll_no = s.roll_no
                WHERE r.roll_no = ? AND r.semester = ?
                """,
                (payload.get("roll_no", ""), str(payload.get("semester", ""))),
            ).fetchone()

        if not row:
            return {"ok": False, "error": "Result not found"}

        return {"ok": True, "result": dict(row)}

    def health_payload(self) -> dict[str, Any]:
        with self.lock:
            success_rate = 100.0
            completed = self.success_count + self.failure_count
            if completed:
                success_rate = round((self.success_count / completed) * 100, 2)

            return {
                "ok": True,
                "server": self.server_id,
                "active_connections": self.active_connections,
                "total_requests": self.total_requests,
                "success_rate": success_rate,
            }


def resolve_server(server_id: str) -> dict[str, Any]:
    for server in BACKEND_SERVERS:
        if server["id"] == server_id:
            return server
    raise ValueError(f"Unknown server id: {server_id}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run one distributed backend node")
    parser.add_argument("--server-id", required=True, choices=[server["id"] for server in BACKEND_SERVERS])
    args = parser.parse_args()

    config = resolve_server(args.server_id)
    BackendNode(config["id"], config["host"], config["port"], config["db"]).run()


if __name__ == "__main__":
    main()
