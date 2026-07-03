$ErrorActionPreference = "Stop"

Write-Host "Seeding distributed SQLite databases..."
python .\db_setup.py

Write-Host "Starting backend nodes, load balancer, and API server in separate PowerShell windows..."
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$PWD'; python .\nodes\node_server.py --server-id server1"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$PWD'; python .\nodes\node_server.py --server-id server2"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$PWD'; python .\nodes\node_server.py --server-id server3"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$PWD'; python .\load_balancer.py --algorithm ml_predictive"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$PWD'; uvicorn api_server:app --reload --host 127.0.0.1 --port 8000"

Write-Host "Backend stack is starting. API: http://127.0.0.1:8000"
