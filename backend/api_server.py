"""HTTP API facade.

React calls this FastAPI server. The API server forwards application requests
to the TCP load balancer, preserving the architecture:
Client -> API Server -> Load Balancer -> Backend Nodes -> Distributed DB.
"""

from __future__ import annotations

import socket
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from config import LOAD_BALANCER_HOST, LOAD_BALANCER_PORT
from protocol import recv_json, send_json

app = FastAPI(title="Distributed Student Examination API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class LoginRequest(BaseModel):
    username: str
    password: str


class ExamFormRequest(BaseModel):
    student_name: str
    roll_no: str
    department: str 
    exam_name: str
    center: str


class ResultRequest(BaseModel):
    roll_no: str
    semester: str


class AlgorithmRequest(BaseModel):
    algorithm: str


class ServerStateRequest(BaseModel):
    server_id: str
    enabled: bool


def lb_request(action: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    """Send one request to the TCP load balancer and return its JSON response."""
    try:
        with socket.create_connection((LOAD_BALANCER_HOST, LOAD_BALANCER_PORT), timeout=5) as sock:
            send_json(sock, {"action": action, "payload": payload or {}})
            return recv_json(sock)
    except OSError as exc:
        raise HTTPException(status_code=503, detail=f"Load balancer unavailable: {exc}") from exc


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/login")
def login(request: LoginRequest) -> dict[str, Any]:
    return lb_request("LOGIN", request.model_dump())


@app.post("/api/exam-form")
def exam_form(request: ExamFormRequest) -> dict[str, Any]:
    return lb_request("EXAM_FORM", request.model_dump())


@app.post("/api/result")
def result(request: ResultRequest) -> dict[str, Any]:
    return lb_request("RESULT", request.model_dump())


@app.get("/api/dashboard/metrics")
def dashboard_metrics() -> dict[str, Any]:
    return lb_request("METRICS")


@app.get("/api/dashboard/servers")
def dashboard_servers() -> dict[str, Any]:
    return lb_request("SERVERS")


@app.get("/api/dashboard/logs")
def dashboard_logs() -> dict[str, Any]:
    return lb_request("LOGS")


@app.post("/api/dashboard/algorithm")
def set_algorithm(request: AlgorithmRequest) -> dict[str, Any]:
    return lb_request("SET_ALGORITHM", request.model_dump())


@app.post("/api/dashboard/server-state")
def set_server_state(request: ServerStateRequest) -> dict[str, Any]:
    return lb_request("SET_SERVER_STATE", request.model_dump())
