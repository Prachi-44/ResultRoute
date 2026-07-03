"""Line-delimited JSON helpers used by the TCP load balancer and nodes."""

from __future__ import annotations

import json
import socket
from typing import Any


def send_json(sock: socket.socket, payload: dict[str, Any]) -> None:
    """Send one JSON message terminated by a newline."""
    data = json.dumps(payload, separators=(",", ":")).encode("utf-8") + b"\n"
    sock.sendall(data)


def recv_json(sock: socket.socket) -> dict[str, Any]:
    """Receive one newline-terminated JSON message."""
    chunks: list[bytes] = []
    while True:
        chunk = sock.recv(4096)
        if not chunk:
            break
        chunks.append(chunk)
        if b"\n" in chunk:
            break

    if not chunks:
        raise ConnectionError("socket closed before a JSON message arrived")

    raw = b"".join(chunks).split(b"\n", 1)[0]
    return json.loads(raw.decode("utf-8"))
