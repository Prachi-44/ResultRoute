"""TCP load balancer for the distributed student examination system."""

from __future__ import annotations

import argparse
import socket
import sqlite3
import threading
import time
from collections import deque
from contextlib import closing
from typing import Any

from config import BACKEND_SERVERS, LOAD_BALANCER_HOST, LOAD_BALANCER_PORT
from protocol import recv_json, send_json


class OnlineRoutingModel:
    """Small online linear model for predictive server routing."""

    def __init__(self) -> None:
        self.weights = [20.0, 80.0, 35.0, 25.0, 15.0, 30.0]
        self.learning_rate = 0.015
        self.training_samples = 0
        self.last_error = 0.0

    def features(self, server: dict[str, Any]) -> list[float]:
        capacity = max(float(server.get("capacity", 1)), 1.0)
        avg_ms = float(server.get("avg_response_ms") or server.get("last_response_ms") or 0.0)
        last_ms = float(server.get("last_response_ms") or avg_ms)
        success_rate = float(server.get("success_rate", 100.0))
        total_requests = float(server.get("total_requests", 0))

        load_ratio = min(float(server.get("active_connections", 0)) / capacity, 1.0)
        latency_ratio = min(avg_ms / 500.0, 1.0)
        failure_risk = min((100.0 - success_rate) / 100.0, 1.0)
        trend_ratio = min(max((last_ms - avg_ms) / 500.0, 0.0), 1.0)
        traffic_confidence = min(total_requests / 50.0, 1.0)

        return [1.0, load_ratio, latency_ratio, failure_risk, trend_ratio, traffic_confidence]

    def predict(self, server: dict[str, Any]) -> float:
        features = self.features(server)
        return round(sum(weight * value for weight, value in zip(self.weights, features)), 2)

    def train(self, server: dict[str, Any], elapsed_ms: float, ok: bool) -> None:
        features = self.features(server)
        predicted = sum(weight * value for weight, value in zip(self.weights, features))
        target = min((elapsed_ms / 5.0) + (0 if ok else 80.0), 200.0)
        error = target - predicted
        self.last_error = round(error, 2)
        self.training_samples += 1

        for index, value in enumerate(features):
            self.weights[index] += self.learning_rate * error * value
            self.weights[index] = max(-150.0, min(250.0, self.weights[index]))


class LoadBalancer:
    def __init__(self, algorithm: str) -> None:
        self.algorithm = algorithm
        self.ml_model = OnlineRoutingModel()
        self.servers = {
            server["id"]: {
                **server,
                "healthy": False,
                "enabled": True,
                "active_connections": 0,
                "last_response_ms": 0.0,
                "avg_response_ms": 0.0,
                "total_requests": 0,
                "success_count": 0,
                "failure_count": 0,
                "success_rate": 100.0,
                "ml_score": 0.0,
            }
            for server in BACKEND_SERVERS
        }
        self.round_robin_index = 0
        self.logs: deque[dict[str, Any]] = deque(maxlen=120)
        self.lock = threading.Lock()

    def run(self) -> None:
        threading.Thread(target=self.health_monitor, daemon=True).start()
        with closing(socket.socket(socket.AF_INET, socket.SOCK_STREAM)) as server:
            server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            server.bind((LOAD_BALANCER_HOST, LOAD_BALANCER_PORT))
            server.listen()
            print(
                f"Load balancer listening on {LOAD_BALANCER_HOST}:{LOAD_BALANCER_PORT} "
                f"using {self.algorithm}"
            )

            while True:
                conn, addr = server.accept()
                thread = threading.Thread(target=self.handle_client, args=(conn, addr), daemon=True)
                thread.start()

    def handle_client(self, conn: socket.socket, _addr: tuple[str, int]) -> None:
        with conn:
            try:
                request = recv_json(conn)
                action = request.get("action")

                if action == "METRICS":
                    send_json(conn, self.metrics())
                    return
                if action == "SERVERS":
                    send_json(conn, {"ok": True, "servers": self.server_list()})
                    return
                if action == "LOGS":
                    send_json(conn, {"ok": True, "logs": list(self.logs)})
                    return
                if action == "SET_ALGORITHM":
                    send_json(conn, self.set_algorithm(request.get("payload", {})))
                    return
                if action == "SET_SERVER_STATE":
                    send_json(conn, self.set_server_state(request.get("payload", {})))
                    return

                response = self.forward_to_backend(request)
                send_json(conn, response)
            except Exception as exc:
                send_json(conn, {"ok": False, "error": str(exc)})

    def forward_to_backend(self, request: dict[str, Any]) -> dict[str, Any]:
        selected = self.select_server()
        if not selected:
            return {"ok": False, "error": "No healthy backend servers are available"}

        server_id = selected["id"]
        started = time.perf_counter()

        with self.lock:
            self.servers[server_id]["active_connections"] += 1
            self.servers[server_id]["total_requests"] += 1

        try:
            with socket.create_connection((selected["host"], selected["port"]), timeout=3) as backend:
                send_json(backend, request)
                response = recv_json(backend)

            elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
            ok = bool(response.get("ok"))
            self.record_result(server_id, ok, elapsed_ms, request.get("action"), response)
            response["handled_by"] = server_id
            response["load_balancer_algorithm"] = self.algorithm
            response["end_to_end_ms"] = elapsed_ms
            return response
        except Exception as exc:
            elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
            self.record_result(server_id, False, elapsed_ms, request.get("action"), {"error": str(exc)})
            with self.lock:
                self.servers[server_id]["healthy"] = False
            return self.retry_failover(request, failed_server=server_id)
        finally:
            with self.lock:
                self.servers[server_id]["active_connections"] = max(
                    0,
                    self.servers[server_id]["active_connections"] - 1,
                )

    def retry_failover(self, request: dict[str, Any], failed_server: str) -> dict[str, Any]:
        alternative = self.select_server(exclude={failed_server})
        if not alternative:
            return {"ok": False, "error": f"{failed_server} failed and no failover node is available"}

        response = self.forward_direct(request, alternative)
        response["failover_from"] = failed_server
        return response

    def forward_direct(self, request: dict[str, Any], selected: dict[str, Any]) -> dict[str, Any]:
        server_id = selected["id"]
        started = time.perf_counter()
        with self.lock:
            self.servers[server_id]["active_connections"] += 1
            self.servers[server_id]["total_requests"] += 1

        try:
            with socket.create_connection((selected["host"], selected["port"]), timeout=3) as backend:
                send_json(backend, request)
                response = recv_json(backend)
            elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
            self.record_result(server_id, bool(response.get("ok")), elapsed_ms, request.get("action"), response)
            response["handled_by"] = server_id
            response["load_balancer_algorithm"] = self.algorithm
            response["end_to_end_ms"] = elapsed_ms
            return response
        except Exception as exc:
            elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
            self.record_result(server_id, False, elapsed_ms, request.get("action"), {"error": str(exc)})
            return {"ok": False, "error": str(exc)}
        finally:
            with self.lock:
                self.servers[server_id]["active_connections"] = max(
                    0,
                    self.servers[server_id]["active_connections"] - 1,
                )

    def select_server(self, exclude: set[str] | None = None) -> dict[str, Any] | None:
        exclude = exclude or set()
        with self.lock:
            healthy = [
                server.copy()
                for server in self.servers.values()
                if server["healthy"] and server["enabled"] and server["id"] not in exclude
            ]

            if not healthy:
                return None

            if self.algorithm == "least_load":
                lowest_load = min(server["active_connections"] for server in healthy)
                candidates = [
                    server
                    for server in healthy
                    if server["active_connections"] == lowest_load
                ]
                return self.rotate_candidate(candidates)

            if self.algorithm == "adaptive":
                scored = [
                    (
                        server["active_connections"] * 100
                        + server["avg_response_ms"]
                        + (100 - server["success_rate"]),
                        server,
                    )
                    for server in healthy
                ]
                best_score = min(score for score, _server in scored)
                candidates = [
                    server
                    for score, server in scored
                    if score == best_score
                ]
                return self.rotate_candidate(candidates)

            if self.algorithm == "ml_predictive":
                scored = [(self.ml_model.predict(server), server) for server in healthy]
                best_score = min(score for score, _server in scored)
                candidates = [
                    server
                    for score, server in scored
                    if score == best_score
                ]
                return self.rotate_candidate(candidates)

            selected = healthy[self.round_robin_index % len(healthy)]
            self.round_robin_index += 1
            return selected

    def rotate_candidate(self, candidates: list[dict[str, Any]]) -> dict[str, Any]:
        selected = candidates[self.round_robin_index % len(candidates)]
        self.round_robin_index += 1
        return selected

    def set_algorithm(self, payload: dict[str, Any]) -> dict[str, Any]:
        requested = payload.get("algorithm")
        allowed = {"round_robin", "least_load", "adaptive", "ml_predictive"}
        if requested not in allowed:
            return {
                "ok": False,
                "error": f"Unsupported algorithm: {requested}",
                "allowed": sorted(allowed),
            }

        with self.lock:
            previous = self.algorithm
            self.algorithm = requested
            self.round_robin_index = 0
            self.logs.appendleft(
                {
                    "time": time.strftime("%H:%M:%S"),
                    "action": "CONTROL",
                    "server": "load-balancer",
                    "ok": True,
                    "response_time_ms": 0,
                    "message": f"Algorithm changed from {previous} to {requested}",
                }
            )

        return {
            "ok": True,
            "message": f"Routing algorithm changed to {requested}",
            "algorithm": requested,
            "previous_algorithm": previous,
        }

    def set_server_state(self, payload: dict[str, Any]) -> dict[str, Any]:
        server_id = payload.get("server_id")
        enabled = bool(payload.get("enabled"))

        with self.lock:
            if server_id not in self.servers:
                return {"ok": False, "error": f"Unknown server id: {server_id}"}

            self.servers[server_id]["enabled"] = enabled
            if not enabled:
                self.servers[server_id]["healthy"] = False
                self.servers[server_id]["active_connections"] = 0

            state = "enabled" if enabled else "disabled"
            self.logs.appendleft(
                {
                    "time": time.strftime("%H:%M:%S"),
                    "action": "CONTROL",
                    "server": server_id,
                    "ok": True,
                    "response_time_ms": 0,
                    "message": f"{server_id} manually {state}",
                }
            )

        return {"ok": True, "server": server_id, "enabled": enabled, "message": f"{server_id} {state}"}

    def record_result(
        self,
        server_id: str,
        ok: bool,
        elapsed_ms: float,
        action: str | None,
        response: dict[str, Any],
    ) -> None:
        with self.lock:
            server = self.servers[server_id]
            server.setdefault("action_counts", {})
            if action:
                server["action_counts"][action] = server["action_counts"].get(action, 0) + 1
            server["last_response_ms"] = elapsed_ms
            server["avg_response_ms"] = (
                elapsed_ms
                if server["avg_response_ms"] == 0
                else round((server["avg_response_ms"] * 0.75) + (elapsed_ms * 0.25), 2)
            )
            if ok:
                server["success_count"] += 1
            else:
                server["failure_count"] += 1
            completed = server["success_count"] + server["failure_count"]
            server["success_rate"] = round((server["success_count"] / completed) * 100, 2)
            self.ml_model.train(server, elapsed_ms, ok)
            server["ml_score"] = self.ml_model.predict(server)

            self.logs.appendleft(
                {
                    "time": time.strftime("%H:%M:%S"),
                    "action": action,
                    "server": server_id,
                    "ok": ok,
                    "response_time_ms": elapsed_ms,
                    "message": response.get("error") or response.get("message") or "request completed",
                    "ml_score": server["ml_score"],
                }
            )

    def health_monitor(self) -> None:
        while True:
            for server in list(self.servers.values()):
                started = time.perf_counter()
                if not server["enabled"]:
                    with self.lock:
                        self.servers[server["id"]]["healthy"] = False
                    continue
                try:
                    with socket.create_connection((server["host"], server["port"]), timeout=1) as sock:
                        send_json(sock, {"action": "HEALTH", "payload": {}})
                        health = recv_json(sock)
                    elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
                    with self.lock:
                        state = self.servers[server["id"]]
                        state["healthy"] = bool(health.get("ok"))
                        state["active_connections"] = health.get(
                            "active_connections",
                            state["active_connections"],
                        )
                        state["last_response_ms"] = elapsed_ms
                        state["success_rate"] = health.get("success_rate", state["success_rate"])
                except Exception:
                    with self.lock:
                        self.servers[server["id"]]["healthy"] = False
            time.sleep(2)

    def server_list(self) -> list[dict[str, Any]]:
        with self.lock:
            return [
                {
                    "id": server["id"],
                    "host": server["host"],
                    "port": server["port"],
                    "healthy": server["healthy"],
                    "enabled": server["enabled"],
                    "active_connections": server["active_connections"],
                    "capacity": server["capacity"],
                    "last_response_ms": server["last_response_ms"],
                    "avg_response_ms": server["avg_response_ms"],
                    "total_requests": server["total_requests"],
                    "success_rate": server["success_rate"],
                    "ml_score": self.ml_model.predict(server),
                    "action_counts": dict(server.get("action_counts", {})),
                }
                for server in self.servers.values()
            ]

    def persisted_counts(self) -> dict[str, Any]:
        totals = {"exam_forms": 0, "results": 0, "students": 0}
        by_server: dict[str, dict[str, int | str]] = {}

        for server in BACKEND_SERVERS:
            counts: dict[str, int | str] = {"exam_forms": 0, "results": 0, "students": 0}
            try:
                with sqlite3.connect(server["db"]) as conn:
                    for table in ["exam_forms", "results", "students"]:
                        value = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                        counts[table] = int(value)
                        totals[table] += int(value)
            except sqlite3.Error as exc:
                counts["error"] = str(exc)
            by_server[server["id"]] = counts

        replicated_students = [
            int(counts.get("students", 0))
            for counts in by_server.values()
            if "error" not in counts
        ]
        replicated_results = [
            int(counts.get("results", 0))
            for counts in by_server.values()
            if "error" not in counts
        ]
        totals["students"] = max(replicated_students, default=0)
        totals["results"] = max(replicated_results, default=0)

        return {"totals": totals, "by_server": by_server}

    def metrics(self) -> dict[str, Any]:
        servers = self.server_list()
        active_servers = [server for server in servers if server["healthy"]]
        total_capacity = sum(server["capacity"] for server in active_servers) or 1
        current_load = sum(server["active_connections"] for server in active_servers)
        utilization = round(current_load / total_capacity, 2)

        if utilization > 0.75:
            recommendation = "Scale out: utilization is above 75%"
        elif utilization < 0.25:
            recommendation = "Scale in: utilization is below 25%"
        else:
            recommendation = "Stable: capacity is balanced"

        success_values = [server["success_rate"] for server in active_servers]
        latency_values = [server["avg_response_ms"] or server["last_response_ms"] for server in active_servers]
        total_requests = sum(server["total_requests"] for server in servers)
        request_distribution = {
            server["id"]: server["total_requests"]
            for server in servers
        }
        action_distribution = {"LOGIN": 0, "EXAM_FORM": 0, "RESULT": 0, "CONTROL": 0}
        for log in self.logs:
            action = log.get("action")
            if action:
                action_distribution[action] = action_distribution.get(action, 0) + 1
        failed_servers = len([server for server in servers if not server["healthy"]])

        return {
            "ok": True,
            "algorithm": self.algorithm,
            "active_servers": len(active_servers),
            "failed_servers": failed_servers,
            "current_load": current_load,
            "total_capacity": total_capacity,
            "total_requests": total_requests,
            "request_distribution": request_distribution,
            "action_distribution": action_distribution,
            "persisted_counts": self.persisted_counts(),
            "utilization": utilization,
            "latency_ms": round(sum(latency_values) / len(latency_values), 2) if latency_values else 0,
            "success_rate": round(sum(success_values) / len(success_values), 2) if success_values else 0,
            "autoscaling_recommendation": recommendation,
            "ml_training_samples": self.ml_model.training_samples,
            "ml_last_error": self.ml_model.last_error,
            "ml_weights": [round(weight, 3) for weight in self.ml_model.weights],
            "logs": list(self.logs),
        }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the TCP load balancer")
    parser.add_argument(
        "--algorithm",
        choices=["round_robin", "least_load", "adaptive", "ml_predictive"],
        default="ml_predictive",
        help="Routing strategy for backend requests",
    )
    args = parser.parse_args()
    LoadBalancer(args.algorithm).run()


if __name__ == "__main__":
    main()
