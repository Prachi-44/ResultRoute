"""Shared configuration for the distributed examination backend."""

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"

LOAD_BALANCER_HOST = "127.0.0.1"
LOAD_BALANCER_PORT = 7000

API_HOST = "127.0.0.1"
API_PORT = 8000

SERVER_CAPACITY = 10

BACKEND_SERVERS = [
    {
        "id": "server1",
        "host": "127.0.0.1",
        "port": 7101,
        "db": str(DATA_DIR / "db_server1.db"),
        "capacity": SERVER_CAPACITY,
    },
    {
        "id": "server2",
        "host": "127.0.0.1",
        "port": 7102,
        "db": str(DATA_DIR / "db_server2.db"),
        "capacity": SERVER_CAPACITY,
    },
    {
        "id": "server3",
        "host": "127.0.0.1",
        "port": 7103,
        "db": str(DATA_DIR / "db_server3.db"),
        "capacity": SERVER_CAPACITY,
    },
]
