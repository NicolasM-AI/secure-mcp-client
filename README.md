# Secure MCP Client

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python: >=3.10](https://img.shields.io/badge/python->=3.10-green.svg)](pyproject.toml)

An enterprise-grade Python SDK, multi-backend tool registry manager, semantic discovery engine, and observability telemetry exporter for the **Secure Model Context Protocol (MCP)** ecosystem.

---

## Table of Contents

- [Overview](#overview)
- [Key Features](#key-features)
- [Architecture & Modules](#architecture--modules)
- [Installation](#installation)
- [Quick Start](#quick-start)
  - [1. MCP Client SDK & CLI](#1-mcp-client-sdk--cli)
  - [2. Multi-Backend Tool Registry](#2-multi-backend-tool-registry)
  - [3. Semantic Tool Search & Discovery](#3-semantic-tool-search--discovery)
  - [4. Observability & Multi-Platform Exporters](#4-observability--multi-platform-exporters)
- [Security & TLS / mTLS](#security--tls--mtls)
- [Configuration Reference](#configuration-reference)
- [Repository Structure](#repository-structure)
- [Documentation](#documentation)
- [License](#license)

---

## Overview

`secure-mcp-client` provides a unified, production-ready client suite for interacting with Secure MCP servers (FastMCP-based). It allows AI agents, microservices, and operators to:

1. **Connect & Dispatch**: Communicate seamlessly across `streamable-http`, Server-Sent Events (`sse`), and local `stdio` subprocess transports.
2. **Manage Tool Registries**: Store, version, retrieve, and delete declarative tool definitions in **PostgreSQL** (with `pgvector` semantic embeddings), **Redis / Valkey**, **MongoDB**, or **Google Cloud Firestore**.
3. **Discover Tools**: Perform semantic natural language searches and filtered metadata queries to find the exact tools needed for an agentic workflow.
4. **Monitor & Export Telemetry**: Query tool call metrics and system events, formatting or pushing telemetry into **Elasticsearch**, **Kibana**, **Grafana Loki / Prometheus**, **Splunk HEC**, or **Arize Phoenix**.
5. **Enforce Enterprise Security**: Support zero-trust TLS 1.2+, custom private CA bundles, mTLS client certificate authentication, and automatic datastore TLS parameter injection.

---

## Key Features

- **Multi-Transport MCP Client**: Asynchronous and synchronous Python clients supporting FastMCP Streamable HTTP, SSE, and Stdio subprocess invocation.
- **Multi-Backend Datastore Support**:
  - **PostgreSQL**: Relational storage with JSONB blocks and optional `pgvector` embeddings for vector similarity search.
  - **Redis / Valkey**: High-performance key-value storage in Hash (`HSET`) or JSON string modes.
  - **MongoDB**: Flexible document-based storage.
  - **Google Cloud Firestore**: Scalable cloud-native document database.
- **Hybrid Semantic Search Engine**:
  - Deterministic 1536-dimensional feature-hashing embedding (no external API keys required).
  - Native integration with **Google Gemini** (`text-embedding-004`) and **OpenAI** (`text-embedding-3-small`).
  - Cosine similarity ranking and pgvector `<=>` distance queries.
- **Full Tool Lifecycle & Schema Normalization**:
  - Comma-separated tag normalization (`identity.tags`).
  - Declarative HTTP/API error mapping with built-in standard HTTP error codes (`400`, `401`, `403`, `404`, `429`, `500`, etc.).
  - Runtime error interpolation and diagnostic clues.
- **Unified Observability Exporters**:
  - **Elasticsearch & Kibana**: Elastic Common Schema (ECS) formatted `_bulk` NDJSON payloads.
  - **Grafana Loki & Prometheus**: JSON log streams and OpenMetrics counters/histograms.
  - **Splunk**: HTTP Event Collector (HEC) compliant JSON payloads.
  - **Arize Phoenix / OpenInference**: OpenTelemetry `TOOL` spans for LLM trace analysis.
- **Zero-Trust TLS / mTLS Utilities**:
  - Centralized CA bundle discovery (`TLS_CA_CERTS`, `SSL_CERT_FILE`, `REQUESTS_CA_BUNDLE`, `VAULT_CACERT`).
  - Mutual TLS (`TLS_CLIENT_CERT`, `TLS_CLIENT_KEY`).
  - Automatic DSN and URI TLS parameter enrichment for Redis, PostgreSQL, and MongoDB.

---

## Architecture & Modules

```
                        ┌──────────────────────────────────────────────┐
                        │              AI Agent / Client               │
                        └───────┬──────────────┬──────────────┬────────┘
                                │              │              │
                    (MCP Tools) │  (Registry)  │  (Search)    │ (Telemetry)
                                ▼              ▼              ▼
                     ┌──────────────────┐ ┌───────────────┐ ┌──────────────────────┐
                     │  mcp_client.py   │ │tool_registry_ │ │observability_client. │
                     │(SecureMCPClient) │ │   client.py   │ │          py          │
                     └─────────┬────────┘ └───────┬───────┘ └──────────┬───────────┘
                               │                  │                    │
                  ┌────────────┴────────┐         │                    ▼
                  │ Transports:         │         │        ┌───────────────────────┐
                  │ • streamable-http   │         │        │ Export Targets:       │
                  │ • sse               │         │        │ • Elasticsearch / ECS │
                  │ • stdio (subprocess)│         │        │ • Kibana Data Views   │
                  └────────────┬────────┘         │        │ • Grafana Loki / Prom │
                               │                  │        │ • Splunk HEC          │
                               ▼                  │        │ • Arize Phoenix       │
                     ┌──────────────────┐         │        └───────────────────────┘
                     │ Secure MCP Server│         │
                     │  (FastMCP-based) │         │
                     └──────────────────┘         │
                                                  ▼
                                      ┌───────────────────────┐
                                      │ Tool Registry Stores: │
                                      │ • PostgreSQL + pgvect │
                                      │ • Redis / Valkey      │
                                      │ • MongoDB             │
                                      │ • Google Firestore    │
                                      └───────────────────────┘
```

| Source File | Role | Description |
|---|---|---|
| [`src/mcp_client.py`](src/mcp_client.py) | **MCP Client SDK & CLI** | Asynchronous and synchronous client for interacting with MCP tools and HTTP endpoints on Secure MCP servers. |
| [`src/tool_registry_client.py`](src/tool_registry_client.py) | **Tool Registry Manager** | CRUD operations, schema normalization, and semantic vector embeddings across PostgreSQL, Redis, MongoDB, and Firestore. |
| [`src/search_tools.py`](src/search_tools.py) | **Discovery CLI** | Interactive and scriptable semantic search engine with block projection and terminal card formatting. |
| [`src/observability_client.py`](src/observability_client.py) | **Telemetry Exporter** | Fetches tool-call metrics and logs, formatting and pushing to Elasticsearch, Kibana, Loki, Prometheus, Splunk, and Phoenix. |
| [`src/tls_utils.py`](src/tls_utils.py) | **TLS & Security Suite** | Provides TLS 1.2+ verification, custom CA loading, mTLS client authentication, and datastore URI enrichment. |

---

## Installation

### Prerequisites
- Python >= 3.10
- [uv](https://github.com/astral-sh/uv) (recommended) or `pip`

### Setup with `uv` (Recommended)

```bash
# Clone the repository
git clone https://github.com/NicolasM-AI/secure-mcp-client.git
cd secure-mcp-client

# Install dependencies into a virtual environment
uv sync
```

### Setup with standard Python `venv`

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

---

## Quick Start

### 1. MCP Client SDK & CLI

#### Python SDK Usage (Async)

```python
import asyncio
from mcp_client import SecureMCPClient

async def main():
    # Connect via Streamable HTTP (default)
    async with SecureMCPClient("http://127.0.0.1:8000/mcp") as client:
        # 1. Ping the server
        is_alive = await client.ping()
        print(f"Server alive: {is_alive}")

        # 2. List tools available in registry
        tools = await client.list_tools(limit=5)
        print(f"Registered tools: {tools}")

        # 3. Search tools semantically
        search_results = await client.search_tools(query="process payment transaction")
        print(f"Search results: {search_results}")

        # 4. Invoke a tool by name with inputs
        result = await client.call_from_config(
            tool_name="get_account_balance",
            inputs={"account_id": "ACC-12345"}
        )
        print(f"Tool execution result: {result}")

if __name__ == "__main__":
    asyncio.run(main())
```

#### Python SDK Usage (Sync)

```python
from mcp_client import SecureMCPClient

client = SecureMCPClient("http://127.0.0.1:8000/mcp")

# Verify connectivity
if client.ping_sync():
    tools = client.list_tools_sync(limit=10)
    print(tools)
```

#### CLI Usage

```bash
# Ping the MCP server
uv run python src/mcp_client.py ping --url http://127.0.0.1:8000/mcp

# List all exposed MCP protocol tools
uv run python src/mcp_client.py mcp-tools --url http://127.0.0.1:8000/mcp

# List registered API tools with pagination
uv run python src/mcp_client.py list-tools --limit 10 --offset 0

# Filter tools by name substring and parameters
uv run python src/mcp_client.py filter-tools --name "account" --params account_id

# Search tools semantically
uv run python src/mcp_client.py search-tools "get customer contact information"

# Execute a tool by name
uv run python src/mcp_client.py call-from-config \
  --tool-name "lookup_user" \
  --inputs '{"user_id": "usr_999"}'

# Execute an arbitrary API call via the server gateway
uv run python src/mcp_client.py call-api GET "https://api.example.com/v1/health"
```

---

### 2. Multi-Backend Tool Registry

Upload, list, inspect, and delete tool definitions across PostgreSQL, Redis, MongoDB, or Firestore.

#### Uploading Tools to PostgreSQL (with automatic pgvector embeddings)

```bash
export PGHOST="127.0.0.1"
export PGPORT="5432"
export PGUSER="mcp"
export PGDATABASE="mcp"
export PGPASSWORD="mcp_secret_password"

# Upload tools from a JSON file or directory
uv run python src/tool_registry_client.py \
  --backend postgre \
  upload path/to/tools.json \
  --standard-http-errors \
  --extra-tags "banking,v1" \
  --replace
```

#### Uploading Tools to Redis / Valkey

```bash
uv run python src/tool_registry_client.py \
  --backend redis \
  --redis-url "redis://127.0.0.1:6379/0" \
  --redis-mode hash \
  upload path/to/tools.json
```

#### Listing & Inspecting Tools

```bash
# List all registered tools in PostgreSQL
uv run python src/tool_registry_client.py --backend postgre list

# Get a specific tool definition
uv run python src/tool_registry_client.py --backend postgre get get_account_balance

# Get only the connection block of a tool
uv run python src/tool_registry_client.py --backend postgre get get_account_balance --block connection
```

---

### 3. Semantic Tool Search & Discovery

The `search_tools.py` utility allows fast querying of tools stored in any registry backend:

```bash
# Natural language semantic query
uv run python src/search_tools.py "retrieve balance for account"

# Search with metadata filters
uv run python src/search_tools.py --tags "accounts" --method GET

# Project only specific blocks (e.g. connection and identity)
uv run python src/search_tools.py "payment transfer" --blocks identity,connection

# Display human-readable terminal summary cards
uv run python src/search_tools.py "customer" --summary

# Interactive REPL mode
uv run python src/search_tools.py -i
```

---

### 4. Observability & Multi-Platform Exporters

Retrieve telemetry from an MCP server or directly from Redis/Valkey, format it, or push it directly into your APM/SIEM platform:

```bash
# Fetch tool call logs as JSON
uv run python src/observability_client.py --url http://127.0.0.1:8000 --format json

# Export in Elastic Common Schema (ECS) / Elasticsearch _bulk format
uv run python src/observability_client.py --url http://127.0.0.1:8000 --format elasticsearch

# Export in Prometheus OpenMetrics format
uv run python src/observability_client.py --url http://127.0.0.1:8000 --format prometheus

# Push telemetry directly to Grafana Loki
uv run python src/observability_client.py \
  --url http://127.0.0.1:8000 \
  --format grafana \
  --push-url "https://loki.example.com/loki/api/v1/push" \
  --api-key "your-bearer-token"

# Push telemetry directly to Splunk HEC
uv run python src/observability_client.py \
  --url http://127.0.0.1:8000 \
  --format splunk \
  --push-url "https://splunk.example.com:8088/services/collector/raw" \
  --api-key "splunk-hec-token"
```

---

## Security & TLS / mTLS

All clients integrate with `tls_utils.py` to enforce zero-trust transport security:

- **Custom Private CA**: Pass `--ca-certs /path/to/ca.pem` or set `TLS_CA_CERTS=/path/to/ca.pem`.
- **Mutual TLS (mTLS)**: Provide client certificates via `--client-cert /path/to/client.crt --client-key /path/to/client.key` or via `TLS_CLIENT_CERT` / `TLS_CLIENT_KEY`.
- **Insecure Development**: Pass `--insecure` or set `TLS_SKIP_VERIFY=true` to bypass verification during local testing.
- **Automatic Datastore URL Enrichment**: When CA or mTLS certs are configured, connection URLs for Redis (`rediss://`), PostgreSQL (`sslmode=verify-full&sslrootcert=...`), and MongoDB (`tls=true&tlsCAFile=...`) are automatically enriched.

---

## Configuration Reference

Key environment variables supported across the suite:

| Environment Variable | Applicable Components | Default | Description |
|---|---|---|---|
| `MCP_SERVER_URL` | `mcp_client.py` | `http://127.0.0.1:8000/mcp` | Base URL for remote MCP server. |
| `TOOL_REGISTRY_BACKEND` | `tool_registry_client.py`, `search_tools.py` | `postgres` | Target backend: `postgres`, `redis`, `mongodb`, or `firestore`. |
| `PGHOST` / `POSTGRES_HOST` | PostgreSQL client | `127.0.0.1` | Hostname for PostgreSQL. |
| `PGPORT` / `POSTGRES_PORT` | PostgreSQL client | `5432` | Port for PostgreSQL. |
| `PGUSER` / `POSTGRES_USER` | PostgreSQL client | `mcp` | Username for PostgreSQL. |
| `PGPASSWORD` / `POSTGRES_PASSWORD` | PostgreSQL client | None | Password for PostgreSQL. |
| `PGDATABASE` / `POSTGRES_DB` | PostgreSQL client | `mcp` | Database name for PostgreSQL. |
| `DATABASE_URL` / `POSTGRES_DSN` | PostgreSQL client | None | Full connection DSN for PostgreSQL. |
| `REDIS_URL` | Redis client | `redis://127.0.0.1:6379/0` | Connection URL for Redis/Valkey. |
| `MONGO_URI` | MongoDB client | `mongodb://localhost:27017` | Connection URI for MongoDB. |
| `GOOGLE_CLOUD_PROJECT` | Firestore client | None | GCP Project ID for Google Cloud Firestore. |
| `GEMINI_API_KEY` | Vector embeddings | None | API key to use Google Gemini `text-embedding-004`. |
| `OPENAI_API_KEY` | Vector embeddings | None | API key to use OpenAI `text-embedding-3-small`. |
| `TLS_CA_CERTS` / `SSL_CERT_FILE` | All TLS connections | System truststore | Path to custom PEM CA certificate bundle. |
| `TLS_CLIENT_CERT` | All TLS connections | None | Path to client certificate file for mTLS. |
| `TLS_CLIENT_KEY` | All TLS connections | None | Path to client private key file for mTLS. |
| `TLS_SKIP_VERIFY` | All TLS connections | `false` | When `1` or `true`, disables TLS certificate verification. |

---

## Repository Structure

```
secure-mcp-client/
├── LICENSE                          # MIT License
├── README.md                        # This project overview & quick start guide
├── documentation.md                 # In-depth architectural & API reference manual
├── pyproject.toml                   # Project metadata & Python dependencies
├── uv.lock                          # Locked dependencies for reproducible builds
├── scripts/
│   └── set_postgre_connection.sh    # Sample environment setup for PostgreSQL
└── src/
    ├── mcp_client.py                # SecureMCPClient SDK & CLI
    ├── tool_registry_client.py      # Multi-backend tool registry management & embeddings
    ├── search_tools.py              # Semantic and metadata tool search engine CLI
    ├── observability_client.py      # Telemetry retrieval, formatting, and push client
    └── tls_utils.py                 # Shared TLS/mTLS configuration and URL enrichment
```

---

## Documentation

For comprehensive API reference, schema definitions, internal algorithms, and production deployment recipes, please read [`documentation.md`](documentation.md).

---

## License

This project is licensed under the [MIT License](LICENSE).
