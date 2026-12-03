export PGHOST='127.0.0.1'
export PGPORT='5432'
export PGUSER='mcp'
export PGDATABASE='mcp'

read -rsp "Database password: " PGPASSWORD
echo
export PGPASSWORD
PYTHONPATH=src uv run python tool_registry_client_v2.py   --backend postgre upload ../tools.json --standard-http-errors   --replace

PYTHONPATH=src uv run python tool_registry_client_v2.py   --backend postgre upload ../tools.json --standard-http-errors   --replace
