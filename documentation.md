# Secure MCP Client — Technical Documentation & Architecture Reference

This document provides a comprehensive technical reference for the **Secure MCP Client** (`secure-mcp-client` / `universal_mcp_server`). It covers system architecture, communication transports, data schemas, API specifications, CLI commands, security and TLS configurations, and integration cookbooks.

---

## Table of Contents

1. [Architecture & Design Principles](#1-architecture--design-principles)
   - [The Secure MCP Ecosystem](#the-secure-mcp-ecosystem)
   - [Transport Abstraction Layer](#transport-abstraction-layer)
   - [Multi-Backend Data Abstraction](#multi-backend-data-abstraction)
   - [Semantic Embeddings & Vector Search Architecture](#semantic-embeddings--vector-search-architecture)
   - [Observability & Telemetry Framework](#observability--telemetry-framework)
   - [Zero-Trust TLS & mTLS Architecture](#zero-trust-tls--mtls-architecture)
2. [Module Reference: SecureMCPClient (`src/mcp_client.py`)](#2-module-reference-securemcpclient-srcmcp_clientpy)
   - [Class Specification](#class-specification)
   - [Core MCP Protocol Methods](#core-mcp-protocol-methods)
   - [High-Level Tool & API Methods](#high-level-tool--api-methods)
   - [Synchronous Wrappers](#synchronous-wrappers)
   - [Result Unwrapping](#result-unwrapping)
   - [CLI Interface Specification](#cli-interface-specification)
3. [Module Reference: ToolRegistryClient (`src/tool_registry_client.py`)](#3-module-reference-toolregistryclient-srctool_registry_clientpy)
   - [Class Specification](#class-specification-1)
   - [Backend Storage Specifications](#backend-storage-specifications)
   - [CRUD & Search Methods](#crud--search-methods)
   - [Semantic Vector Embedding Functions](#semantic-vector-embedding-functions)
   - [Tag & Error Normalization Utilities](#tag--error-normalization-utilities)
   - [CLI Interface Specification](#cli-interface-specification-1)
4. [Module Reference: Tool Search Engine (`src/search_tools.py`)](#4-module-reference-tool-search-engine-srcsearch_toolspy)
   - [Search Mechanics & Filtering](#search-mechanics--filtering)
   - [Block Projections](#block-projections)
   - [Output Formats & Card Views](#output-formats--card-views)
   - [Interactive REPL Mode](#interactive-repl-mode)
   - [CLI Interface Specification](#cli-interface-specification-2)
5. [Module Reference: Observability Client & Exporters (`src/observability_client.py`)](#5-module-reference-observability-client--exporters-srcobservability_clientpy)
   - [Telemetry Data Model](#telemetry-data-model)
   - [Ingestion Sources](#ingestion-sources)
   - [Platform Exporters & Formats](#platform-exporters--formats)
   - [API Methods & Synchronous Wrappers](#api-methods--synchronous-wrappers)
   - [CLI Interface Specification](#cli-interface-specification-3)
6. [Module Reference: TLS & Security Suite (`src/tls_utils.py`)](#6-module-reference-tls--security-suite-srctls_utilspy)
   - [CA Certificate Bundle Resolution](#ca-certificate-bundle-resolution)
   - [mTLS Client Certificate Resolution](#mtls-client-certificate-resolution)
   - [SSLContext & HTTPX Verify Resolvers](#sslcontext--httpx-verify-resolvers)
   - [Connection String & URL TLS Enrichment](#connection-string--url-tls-enrichment)
7. [Tool Definition Canonical Schema Specification](#7-tool-definition-canonical-schema-specification)
   - [Schema Blocks Overview](#schema-blocks-overview)
   - [Field-by-Field Reference](#field-by-field-reference)
   - [Complete Tool JSON Example](#complete-tool-json-example)
8. [End-to-End Cookbooks](#8-end-to-end-cookbooks)
   - [Cookbook 1: Local Subprocess Development with Stdio & Mock Server](#cookbook-1-local-subprocess-development-with-stdio--mock-server)
   - [Cookbook 2: Production HTTPS MCP Server with Mutual TLS (mTLS)](#cookbook-2-production-https-mcp-server-with-mutual-tls-mtls)
   - [Cookbook 3: Batch Uploading Tools to PostgreSQL with pgvector Embeddings](#cookbook-3-batch-uploading-tools-to-postgresql-with-pgvector-embeddings)
   - [Cookbook 4: Dynamic Agent Discovery & Execution Loop](#cookbook-4-dynamic-agent-discovery--execution-loop)
   - [Cookbook 5: Exporting Telemetry to Grafana Loki & Splunk HEC](#cookbook-5-exporting-telemetry-to-grafana-loki--splunk-hec)

---

## 1. Architecture & Design Principles

### The Secure MCP Ecosystem

The Model Context Protocol (MCP) defines an open standard enabling large language models (LLMs) and autonomous agents to securely access external tools, resources, and contexts. The **Secure MCP Client** (`secure-mcp-client`) acts as the primary access layer, client SDK, and operational toolkit for this architecture.

```mermaid
flowchart TD
    subgraph ClientLayer["Secure MCP Client Suite"]
        CLI["CLI Commands\n(mcp_client.py, search_tools.py, etc.)"]
        SDK["Python SDK\n(SecureMCPClient, ToolRegistryClient)"]
        TLS["TLS & Security Suite\n(tls_utils.py)"]
    end

    subgraph TransportLayer["Communication Transports"]
        HTTP["Streamable HTTP\n(/mcp)"]
        SSE["Server-Sent Events\n(/sse)"]
        STDIO["Stdio Subprocess\n(python server.py)"]
    end

    subgraph ServerLayer["Secure MCP Server (FastMCP)"]
        SRV["MCP Server Core\n(server.py)"]
        GATEWAY["API Gateway & Auth\n(call_api, OAuth2, Vault)"]
    end

    subgraph StorageLayer["Tool Registry Backends"]
        PG[("PostgreSQL + pgvector")]
        REDIS[("Redis / Valkey")]
        MONGO[("MongoDB")]
        FS[("Google Cloud Firestore")]
    end

    subgraph ObservabilityLayer["Telemetry & APM"]
        OBS_CLIENT["ObservabilityClient\n(observability_client.py)"]
        ELASTIC["Elasticsearch / Kibana\n(ECS NDJSON)"]
        LOKI["Grafana Loki & Prometheus\n(Streams + OpenMetrics)"]
        SPLUNK["Splunk HEC"]
        PHOENIX["Arize Phoenix\n(OTEL Spans)"]
    end

    CLI --> SDK
    SDK --> TLS
    SDK --> TransportLayer
    TransportLayer --> SRV
    SRV --> GATEWAY

    SDK --> StorageLayer
    SRV --> StorageLayer

    SRV -.-> OBS_CLIENT
    OBS_CLIENT --> ELASTIC
    OBS_CLIENT --> LOKI
    OBS_CLIENT --> SPLUNK
    OBS_CLIENT --> PHOENIX
```

### Transport Abstraction Layer

The client supports three distinct transport mechanisms through `FastMCP` client transports:

1. **`streamable-http` (HTTP/1.1 or HTTP/2 POST/SSE streaming)**: The default production transport for networked microservices. Uses chunked transfer and bidirectional streaming over standard HTTP ports.
2. **`sse` (Server-Sent Events)**: Long-lived unidirectional event streams from server to client with separate HTTP POST requests for client messages.
3. **`stdio` (Standard Input / Output Subprocessing)**: Spawns the MCP server executable (e.g., `server.py`) as a direct child process using pipes. Ideal for local development, air-gapped systems, and integration tests where network listeners are unnecessary.

### Multi-Backend Data Abstraction

To support different deployment architectures (Kubernetes, serverless, edge, on-premise), the tool registry decouples business logic from storage through `ToolRegistryClient`. The registry supports:

- **PostgreSQL**: Stores relational metadata and JSONB tool definitions alongside vector embeddings for similarity searching via `pgvector`.
- **Redis / Valkey**: Supports in-memory fast lookups via Hash mode (`HSET tools <tool_name> <json>`) or JSON string mode (`SET tools <json_array>`).
- **MongoDB**: Stores tools as standalone BSON documents with indexing on `identity.name` and tags.
- **Google Cloud Firestore**: Scalable NoSQL document storage in collections with automatic document ID mapping.

### Semantic Embeddings & Vector Search Architecture

The client incorporates an embedding architecture for natural-language tool discovery:

1. **Embedding Generation Pipeline**:
   - When configured, queries the **Google Gemini API** (`text-embedding-004`) via `GEMINI_API_KEY` or `GOOGLE_API_KEY`.
   - Alternatively, queries the **OpenAI API** (`text-embedding-3-small`) via `OPENAI_API_KEY`.
   - **Deterministic Fallback**: If no API keys are present or external network calls fail, the client generates a 1536-dimensional normalized vector using signed n-gram hashing (token unigrams, bigrams, and character n-grams). This guarantees reproducible embeddings in any environment.
2. **Text Representation**:
   Before embedding, a tool is serialized into a textual signature combining:
   `Name: {name} | Group: {group} | Category: {category} | Description: {description} | Tags: {tags} | Connection: {method} {url} | Parameters: {params}`.
3. **Similarity Calculation**:
   - In PostgreSQL: Vector similarity is evaluated via `pgvector`'s cosine distance operator `<=>`.
   - In-Memory (Redis, Mongo, Firestore fallback): Evaluated using Python's `cosine_similarity(v1, v2)` function:
     $$\text{cosine\_similarity}(\mathbf{u}, \mathbf{v}) = \frac{\mathbf{u} \cdot \mathbf{v}}{\|\mathbf{u}\|_2 \|\mathbf{v}\|_2}$$

### Observability & Telemetry Framework

Telemetry collection tracks both:
- **Tool Call Records**: Captured whenever an MCP tool is invoked, recording `unique_tool_call_id`, `session_id`, `user_id`, `organization_id`, `tool_name`, `lead_time_ms`, status code, inputs, outputs, and errors.
- **System Events**: Internal server events including startup, connection initialization, gateway auth refreshes, rate-limiting violations, and runtime exceptions.

The client formats or delivers this data directly to industry-standard APM and logging solutions without requiring intermediate log-forwarding sidecars.

### Zero-Trust TLS & mTLS Architecture

All external connections (HTTP, SSE, Redis TLS, PostgreSQL TLS, MongoDB TLS) adhere to zero-trust transport security:
- Enforces TLS 1.2+ minimum cipher suites.
- Resolves private enterprise CA bundles automatically from standard environment variables.
- Supports mutual TLS (mTLS) client certificate presentation (`TLS_CLIENT_CERT` / `TLS_CLIENT_KEY`).
- Enriches datastore connection strings dynamically with required TLS flags (`sslmode=verify-full`, `sslrootcert`, `tlsCAFile`).

---

## 2. Module Reference: SecureMCPClient (`src/mcp_client.py`)

The `SecureMCPClient` class provides high-level programmatic and command-line access to any FastMCP server implementing the Secure MCP protocol.

### Class Specification

```python
class SecureMCPClient:
    def __init__(
        self,
        url: Optional[str] = None,
        *,
        transport: Optional[str] = None,
        headers: Optional[Dict[str, str]] = None,
        verify: Optional[Union[bool, str, Any]] = None,
        ca_certs: Optional[str] = None,
        client_cert: Optional[str] = None,
        client_key: Optional[str] = None,
        server_script: Union[str, os.PathLike] = DEFAULT_SERVER_SCRIPT,
        server_config: Optional[str] = None,
        tools_path: Optional[str] = None,
        mock_mode: bool = False,
        server_args: Optional[List[str]] = None,
        env: Optional[Dict[str, str]] = None,
        python_executable: str = sys.executable,
    ) -> None: ...
```

#### Constructor Parameters

| Parameter | Type | Default | Description |
|---|---|---|---|
| `url` | `str` | `MCP_SERVER_URL` or `http://127.0.0.1:8000/mcp` | Server URL when connecting over HTTP or SSE. |
| `transport` | `str` | Auto-detected | Transport type: `'streamable-http'`, `'sse'`, or `'stdio'`. |
| `headers` | `dict` | `None` | HTTP headers sent with each request (e.g., `Authorization`). |
| `verify` | `bool \| str \| SSLContext` | `None` | SSL verification control: `False` to skip, path to CA bundle, or explicit `SSLContext`. |
| `ca_certs` | `str` | `None` | Path to custom PEM CA certificate file. |
| `client_cert` | `str` | `None` | Path to client certificate file for mTLS. |
| `client_key` | `str` | `None` | Path to client private key file for mTLS. |
| `server_script` | `str \| Path` | `src/server.py` | Path to the server Python script when using `stdio` transport. |
| `server_config` | `str` | `None` | Path to `server_config.json` passed to server script over `stdio`. |
| `tools_path` | `str` | `None` | Path to tools JSON file/directory passed over `stdio`. |
| `mock_mode` | `bool` | `False` | Spawns server in mock execution mode when using `stdio`. |
| `server_args` | `list[str]` | `None` | Extra command-line arguments passed to the server script. |
| `env` | `dict` | `None` | Custom environment variables dictionary for the spawned `stdio` process. |
| `python_executable`| `str` | `sys.executable` | Python interpreter used to spawn the `stdio` subprocess. |

#### Context Manager Lifecycle

`SecureMCPClient` can be used as an async context manager to maintain an open session across multiple calls:

```python
async with SecureMCPClient("http://127.0.0.1:8000/mcp") as client:
    alive = await client.ping()
    tools = await client.list_tools()
```

If called outside a context manager, individual methods instantiate and tear down ephemeral connections automatically.

---

### Core MCP Protocol Methods

#### `async ping() -> bool`
Sends a ping request to verify server connectivity. Returns `True` on success. Falls back to calling `list_mcp_tools()` if the ping method is not implemented on the server.

#### `async list_mcp_tools() -> List[Dict[str, Any]]`
Queries the low-level MCP protocol `list_tools` endpoint, returning the native MCP tool descriptors containing `name`, `description`, and `inputSchema`.

#### `async call_tool(name: str, arguments: Optional[Dict[str, Any]] = None) -> Any`
Invokes an arbitrary MCP protocol tool by its registered name, automatically pruning `None` argument values and unwrapping the structured FastMCP result.

---

### High-Level Tool & API Methods

#### `async list_tools(limit: Optional[int] = None, offset: int = 0) -> Dict[str, Any]`
Retrieves registered API tools stored in the server's `ToolRegistry`. Supports pagination via `limit` and `offset`.

#### `async filter_tools(...) -> Dict[str, Any]`
Filters registered tools based on metadata:
```python
await client.filter_tools(
    name="account",                  # Substring match on identity.name
    auth=True,                       # Filter by presence of authentication config
    params=["account_id"],           # Required input parameter names
    annotations={"readOnly": True},  # Annotation key-value matching
    limit=10,
    offset=0
)
```

#### `async search_tools(...) -> Dict[str, Any]`
Performs semantic similarity and keyword searches:
```python
await client.search_tools(
    query="transfer funds between checking accounts",
    limit=5,
    offset=0,
    name="transfer",
    tags=["banking", "payments"],
    method="POST",
    category="transactions",
    group="core_banking",
    author="FinTechTeam",
    editor="ReleaseBot",
    version="v1.2",
    block="connection",             # Return only the connection block
    blocks=["identity", "data"]     # Return multiple projected blocks
)
```

#### `async call_api(...) -> Dict[str, Any]`
Instructs the server gateway to perform an HTTP request against an upstream API:
```python
await client.call_api(
    method="GET",
    url="https://api.banking.example.com/v1/accounts",
    headers={"Accept": "application/json"},
    params={"status": "active"},
    body=None,
    auth_config={"type": "bearer", "key": "secret_token"},
    gateway_context={"session_id": "sess_123"}
)
```

#### `async call_from_config(...) -> Dict[str, Any]`
Executes a tool by name from the server's registry, or from an inline configuration:
```python
await client.call_from_config(
    tool_name="get_account_balance",
    inputs={"account_id": "ACC-9988"},
    config=None,                    # Or inline tool definition dict
    gateway_context={"user_id": "usr_001"}
)
```

---

### Synchronous Wrappers

Every async method provides a matching `*_sync` counterpart executed via `asyncio.run()`:
- `ping_sync() -> bool`
- `list_mcp_tools_sync() -> List[Dict[str, Any]]`
- `call_tool_sync(name, arguments) -> Any`
- `list_tools_sync(limit, offset) -> Dict[str, Any]`
- `filter_tools_sync(...) -> Dict[str, Any]`
- `search_tools_sync(...) -> Dict[str, Any]`
- `call_api_sync(...) -> Dict[str, Any]`
- `call_from_config_sync(...) -> Dict[str, Any]`

---

### Result Unwrapping

FastMCP wraps execution responses in content blocks (e.g. `CallToolResult(content=[TextContent(text='{...}')])`). The function `unwrap_mcp_result(result: Any) -> Any` safely parses:
1. Native primitives (`dict`, `list`, `str`, `int`, `float`, `bool`).
2. Text content blocks containing valid JSON strings (parsed into Python dicts).
3. Structured content objects containing a `"result"` key.
4. Raw data attributes.

---

### CLI Interface Specification

Command-line usage for `src/mcp_client.py`:

```bash
uv run python src/mcp_client.py [GLOBAL_OPTIONS] COMMAND [COMMAND_OPTIONS]
```

#### Global Options

- `--url URL`: MCP server URL for HTTP/SSE (defaults to `$MCP_SERVER_URL` or `http://127.0.0.1:8000/mcp`).
- `--transport {streamable-http, sse, stdio}`: Transport protocol.
- `--header HEADER`: HTTP headers formatted as `Key:Value` (repeatable).
- `--ca-certs CA_CERTS`: Path to custom CA certificate bundle file.
- `--insecure`, `--skip-verify`: Disable TLS verification.
- `--client-cert CLIENT_CERT`: Path to client certificate for mTLS.
- `--client-key CLIENT_KEY`: Path to client private key for mTLS.
- `--server-script SCRIPT`: Path to `server.py` when using `stdio`.
- `--server-config CONFIG`, `-f CONFIG`: Path to `server_config.json` for `stdio`.
- `--tools-path PATH`: Path to tools JSON or directory for `stdio`.
- `--mock-mode`: Run server in mock mode under `stdio`.

#### Subcommands

##### `ping`
```bash
uv run python src/mcp_client.py ping
```

##### `mcp-tools`
```bash
uv run python src/mcp_client.py mcp-tools
```

##### `list-tools`
```bash
uv run python src/mcp_client.py list-tools [--limit LIMIT] [--offset OFFSET]
```

##### `filter-tools`
```bash
uv run python src/mcp_client.py filter-tools \
  [--name NAME] \
  [--auth | --no-auth] \
  [--params PARAM [PARAM ...]] \
  [--annotations ANNOTATIONS_JSON_OR_FILE] \
  [--limit LIMIT] \
  [--offset OFFSET]
```

##### `search-tools`
```bash
uv run python src/mcp_client.py search-tools [QUERY] \
  [--name NAME] \
  [--tags TAGS] \
  [--method METHOD] \
  [--category CATEGORY] \
  [--group GROUP] \
  [--block BLOCK] \
  [--blocks BLOCK [BLOCK ...]] \
  [--limit LIMIT] \
  [--offset OFFSET]
```

##### `call-api`
```bash
uv run python src/mcp_client.py call-api METHOD URL \
  [--headers HEADERS_JSON_OR_FILE] \
  [--params PARAMS_JSON_OR_FILE] \
  [--body BODY_JSON_OR_FILE] \
  [--auth-config AUTH_JSON_OR_FILE]
```

##### `call-from-config`
```bash
uv run python src/mcp_client.py call-from-config \
  [--tool-name TOOL_NAME] \
  [--inputs INPUTS_JSON_OR_FILE] \
  [--config CONFIG_JSON_OR_FILE]
```

##### `call`
```bash
uv run python src/mcp_client.py call TOOL_NAME [--args ARGS_JSON_OR_FILE]
```

*Note: In any argument accepting JSON, prefixing the string with `@` loads the JSON directly from a file (e.g., `--inputs @inputs.json`).*

---

## 3. Module Reference: ToolRegistryClient (`src/tool_registry_client.py`)

`ToolRegistryClient` manages tool definitions across persistent datastores, handles schema validation and normalization, generates semantic vector embeddings, and maps declarative error models.

### Class Specification

```python
class ToolRegistryClient:
    def __init__(
        self,
        backend: str,
        *,
        # Redis options
        redis_client: Any = None,
        redis_url: Optional[str] = None,
        redis_collection: Optional[str] = None,
        redis_mode: str = "hash",
        # Firestore options
        firestore_collection: Any = None,
        firestore_client: Any = None,
        project_id: Optional[str] = None,
        firestore_database: Optional[str] = None,
        firestore_credentials: Any = None,
        # MongoDB options
        mongo_collection: Any = None,
        mongo_client: Any = None,
        mongo_uri: Optional[str] = None,
        mongo_db: Optional[str] = None,
        # PostgreSQL options
        postgres_conn: Any = None,
        postgres_dsn: Optional[str] = None,
        postgres_host: Optional[str] = None,
        postgres_port: Optional[Union[int, str]] = None,
        postgres_user: Optional[str] = None,
        postgres_password: Optional[str] = None,
        postgres_dbname: Optional[str] = None,
        postgres_db: Optional[str] = None,
        postgres_sslmode: Optional[str] = None,
        # Shared overrides
        collection: Optional[str] = None,
        table: Optional[str] = None,
        embed_fn: Optional[Callable[[str], Sequence[float]]] = None,
        vector_column: Optional[str] = None,
        vector_dimensions: Optional[int] = None,
        ensure_schema: bool = True,
        ca_certs: Optional[str] = None,
        **extra_kwargs: Any,
    ) -> None: ...
```

---

### Backend Storage Specifications

#### 1. PostgreSQL (`backend="postgres"`)

When `ensure_schema=True` (default), the client executes the following DDL, creating the table and indexes if they do not exist:

```sql
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS tools (
    id SERIAL PRIMARY KEY,
    name VARCHAR(255) NOT NULL UNIQUE,
    description TEXT,
    version VARCHAR(50),
    tags TEXT,
    "group" VARCHAR(255),
    category VARCHAR(255),
    author VARCHAR(255),
    editor VARCHAR(255),
    identity JSONB,
    connection JSONB,
    data JSONB,
    schema_control JSONB,
    errors JSONB,
    throttling JSONB,
    rate_limiting JSONB,
    annotations JSONB,
    idempotency JSONB,
    embedding vector(1536),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_tools_name ON tools (name);
CREATE INDEX IF NOT EXISTS idx_tools_tags ON tools (tags);
CREATE INDEX IF NOT EXISTS idx_tools_group ON tools ("group");
CREATE INDEX IF NOT EXISTS idx_tools_category ON tools (category);
CREATE INDEX IF NOT EXISTS idx_tools_embedding_hnsw
    ON tools USING hnsw (embedding vector_cosine_ops);
```

#### 2. Redis / Valkey (`backend="redis"`)

Supports two storage layouts configurable via `redis_mode`:
- **`hash` (Default)**: Stores tools as individual fields in a Redis Hash at key `tools` (or custom collection):
  `HSET tools <tool_name> <serialized_tool_json>`
- **`json`**: Stores the entire tool registry as a single JSON array under key `tools`:
  `SET tools "[{...}, {...}]"`

#### 3. MongoDB (`backend="mongodb"`)

Tools are stored in database `mcp` (or custom `--mongo-db`), collection `tools`. A unique index on `identity.name` is created automatically.

#### 4. Google Cloud Firestore (`backend="firestore"`)

Stored in Firestore collection `tools`. Each document ID matches the sanitized tool name (`identity.name`).

---

### CRUD & Search Methods

#### `upload(source: Any, replace: bool = False, default_tags: Any = None, extra_tags: Any = None, default_errors: Any = None, standard_http_errors: bool = False) -> int`
Uploads tool definitions from a JSON file, directory of JSON files, raw dict, or list of dicts.
- `replace=True`: Deletes any existing tools in the database that are not part of the uploaded batch.
- `standard_http_errors=True`: Populates default error descriptions for HTTP 400, 401, 403, 404, 429, 500, etc.

#### `list_tools(limit: Optional[int] = None, offset: int = 0) -> List[Dict[str, Any]]`
Lists tools ordered by name, supporting pagination.

#### `get_tool(name: str, block: Optional[str] = None, blocks: Optional[Sequence[str]] = None) -> Optional[Dict[str, Any]]`
Retrieves a single tool definition. Supports block projections (e.g. `block="connection"`).

#### `delete_tool(name: str) -> bool`
Deletes a tool by name. Returns `True` if a record was removed.

#### `search(query: Optional[str] = None, limit: int = 10, offset: int = 0, block: Optional[str] = None, blocks: Optional[Sequence[str]] = None, **filters: Any) -> Dict[str, Any]`
Searches tools using semantic vector similarity and metadata filtering. Returns a dictionary with `total`, `limit`, `offset`, and `tools`.

#### `backfill_embeddings(batch_size: int = 100) -> int`
Scans PostgreSQL for rows where `embedding IS NULL`, generates embeddings using `embed_fn`, and updates the rows in batches.

---

### Semantic Vector Embedding Functions

#### `compute_semantic_embedding(text: str, dimensions: int = 1536) -> List[float]`
Generates a deterministic 1536-dimensional unit-normalized embedding vector using signed hash projection over token unigrams, bigrams, and character n-grams. Does not make external network requests.

#### `resolve_default_embed_fn(dimensions: int = 1536) -> Callable[[str], List[float]]`
Resolves the best available embedding function:
1. Google Gemini `text-embedding-004` (if `GEMINI_API_KEY` or `GOOGLE_API_KEY` is set).
2. OpenAI `text-embedding-3-small` (if `OPENAI_API_KEY` is set).
3. `compute_semantic_embedding` fallback.

#### `cosine_similarity(v1: Sequence[float], v2: Sequence[float]) -> float`
Calculates standard cosine similarity between two numeric vectors:
$$\cos(\theta) = \frac{\mathbf{v_1} \cdot \mathbf{v_2}}{\|\mathbf{v_1}\|_2 \|\mathbf{v_2}\|_2}$$

---

### Tag & Error Normalization Utilities

#### `normalize_tags(tags: Any, extra_tags: Any = None, default_tags: Any = None) -> str`
Normalizes tool tags into a lowercase, deduplicated comma-separated string (`"banking,accounts,v1"`).

#### `normalize_tool_errors(errors: Any, default_errors: Optional[Dict[str, Any]] = None, include_standard_http_errors: bool = False) -> Dict[str, Union[str, Dict[str, Any]]]`
Coerces error mappings into a canonical dictionary of error code strings mapped to descriptions or structured metadata.

**Standard HTTP Error Descriptions Table:**

| Status Code | Default Error Description |
|---|---|
| `400` | Bad request: invalid or malformed input parameters. |
| `401` | Unauthorized: authentication credentials are missing, invalid, or expired. |
| `403` | Forbidden: insufficient permissions to access the requested resource. |
| `404` | Not found: the requested resource does not exist. |
| `409` | Conflict: request conflicts with the current state of the target resource. |
| `422` | Unprocessable entity: semantic validation failed on request payload. |
| `429` | Too many requests: upstream or gateway rate limit exceeded. |
| `500` | Internal server error: upstream API encountered an unexpected failure. |
| `502` | Bad gateway: upstream API returned an invalid response. |
| `503` | Service unavailable: upstream API is temporarily unavailable. |
| `504` | Gateway timeout: upstream API did not respond in time. |

#### `resolve_tool_execution_error(tool: Dict[str, Any], status_code: Optional[int], raw_error: Any) -> Dict[str, Any]`
Resolves execution errors against the tool's declarative `errors` block, performing string template substitution for variables like `{status_code}`, `{tool_name}`, `{url}`, and `{reason}`.

---

### CLI Interface Specification

```bash
uv run python src/tool_registry_client.py [CONNECTION_FLAGS] COMMAND [COMMAND_FLAGS]
```

#### Connection Flags
- `--backend`, `-b`: Target store: `postgre`, `redis`, `mongo`, or `firestore` (Required).
- `--collection`, `-c`: Target collection/table name (default: `tools`).
- `--postgres-host`, `--postgres-port`, `--postgres-user`, `--postgres-password`, `--postgres-db`, `--postgres-dsn`, `--postgres-sslmode`.
- `--redis-url`, `--redis-mode {hash, json}`.
- `--mongo-uri`, `--mongo-db`.
- `--project-id`, `--firestore-database`.
- `--ca-certs`: PEM CA bundle path for datastore TLS.

#### Subcommands

##### `upload`
```bash
uv run python src/tool_registry_client.py -b postgre upload <path_or_json> \
  [--replace] \
  [--default-tags "tag1,tag2"] \
  [--extra-tags "extra1,extra2"] \
  [--default-errors @default_errors.json] \
  [--standard-http-errors]
```

##### `list`
```bash
uv run python src/tool_registry_client.py -b postgre list
```

##### `get`
```bash
uv run python src/tool_registry_client.py -b postgre get <tool_name> \
  [--block BLOCK] \
  [--blocks BLOCK1,BLOCK2]
```

##### `delete`
```bash
uv run python src/tool_registry_client.py -b postgre delete <tool_name>
```

##### `search`
```bash
uv run python src/tool_registry_client.py -b postgre search [QUERY] \
  [--name NAME] \
  [--tags TAGS] \
  [--method METHOD] \
  [--category CATEGORY] \
  [--group GROUP] \
  [--block BLOCK] \
  [--limit LIMIT] \
  [--offset OFFSET]
```

##### `backfill-embeddings`
```bash
uv run python src/tool_registry_client.py -b postgre backfill-embeddings [--batch-size 100]
```

---

## 4. Module Reference: Tool Search Engine (`src/search_tools.py`)

`search_tools.py` is a standalone CLI utility and interactive search shell built on top of `ToolRegistryClient`.

### Search Mechanics & Filtering

The search utility combines:
1. **Semantic Vector Search**: When a free-text `query` is passed, it generates a query vector and computes cosine similarity against stored embeddings.
2. **Metadata Filtering**: Exact and substring matching on tool properties (`name`, `tags`, `method`, `category`, `group`, `author`, `editor`, `version`).

### Block Projections

Clients can request partial tool definitions to save bandwidth:
- `--block connection`: Extracts only `connection` block and `name`.
- `--blocks identity,connection`: Extracts multiple blocks.

### Output Formats & Card Views

- **Default (Full JSON Envelope)**: Prints complete JSON response containing `total`, `limit`, `offset`, and list of `tools`.
- **`--only-tools`**: Outputs only the bare JSON array of tool definitions.
- **`--single`**: Outputs only the first matching tool object directly (ideal for piping to `jq` or file generation).
- **`--summary`, `--card`**: Renders formatted ANSI color summary cards in the terminal:

```
[1] get_account_balance (v1.0.0)
    Tags:        accounts, core-banking, read
    Category:    accounts | Group: banking
    Author:      FinTech Core <core@example.com>
    HTTP Target: GET https://api.bank.com/v1/accounts/{id}/balance
    Description: Retrieve the real-time ledger and available balance for an account.
```

### Interactive REPL Mode

Running `search_tools.py -i` launches an interactive search loop. Type queries or filters, view paginated results, and inspect individual tool blocks dynamically.

### CLI Interface Specification

```bash
uv run python src/search_tools.py [QUERY] [OPTIONS]
```

| Option | Type | Default | Description |
|---|---|---|---|
| `query` | `str` | `None` | Positional semantic query string. |
| `--query`, `-q` | `str` | `None` | Alternative flag for semantic query string. |
| `--name` | `str` | `None` | Filter by tool name (exact or substring). |
| `--tags` | `str` | `None` | Filter by comma-separated tags. |
| `--method` | `str` | `None` | Filter by HTTP method (GET, POST, etc.). |
| `--category` | `str` | `None` | Filter by tool category. |
| `--group` | `str` | `None` | Filter by tool group. |
| `--author` | `str` | `None` | Filter by tool author. |
| `--editor` | `str` | `None` | Filter by tool editor. |
| `--version` | `str` | `None` | Filter by tool version. |
| `--block` | `str` | `None` | Project a single block. |
| `--blocks` | `str` | `None` | Project comma-separated blocks. |
| `--limit`, `-n` | `int` | `10` | Maximum results to return. |
| `--offset` | `int` | `0` | Pagination offset. |
| `--include-embedding` | `flag` | `False` | Include 1536-dim vector in JSON output. |
| `--only-tools` | `flag` | `False` | Output only the array of tools. |
| `--single` | `flag` | `False` | Output first tool directly as an object. |
| `--summary`, `--card` | `flag` | `False` | Print formatted summary cards. |
| `--interactive`, `-i` | `flag` | `False` | Run interactive REPL loop. |
| `--backend`, `-b` | `str` | Auto-detect | Datastore backend (`postgre`, `redis`, `mongo`, `firestore`). |

---

## 5. Module Reference: Observability Client & Exporters (`src/observability_client.py`)

`ObservabilityClient` retrieves, filters, formats, and pushes tool-call records and system events to third-party telemetry and observability engines.

### Telemetry Data Model

#### 1. Tool Call Records
Structured telemetry generated for every tool invocation:
```json
{
  "unique_tool_call_id": "call_abc123",
  "tool_name": "get_account_balance",
  "session_id": "sess_999",
  "user_id": "usr_42",
  "organization_id": "org_enterprise",
  "agent_id": "agent_gpt4",
  "timestamp_iso": "2026-12-03T10:00:00Z",
  "lead_time_ms": 42.5,
  "status_code": 200,
  "success": true,
  "http_request": {
    "method": "GET",
    "url": "https://api.bank.com/v1/accounts/123/balance"
  },
  "input_params": {"account_id": "123"},
  "output_params": {"balance": 15000.00, "currency": "EUR"},
  "error_code": null,
  "error_message": null
}
```

#### 2. System Events
Operational events generated by the MCP server and gateway:
```json
{
  "event_id": "evt_xyz789",
  "category": "auth",
  "severity": "info",
  "component": "OAuth2TokenManager",
  "message": "Token refreshed successfully for service 'core-banking'.",
  "timestamp_iso": "2026-12-03T10:00:00Z",
  "metrics": {"duration_ms": 12.1}
}
```

---

### Ingestion Sources

`ObservabilityClient` can source records from:
1. **Remote MCP Server HTTP API**: Queries `http://127.0.0.1:8000/observability/tool-calls` and `/observability/system`.
2. **Direct Redis / Valkey Datastore**: Connects directly to the Redis telemetry stream or hash via `redis_url`.
3. **In-Memory Manager**: Direct Python object references in embedded server architectures.

---

### Platform Exporters & Formats

The client implements converters for major monitoring ecosystems:

| Platform Alias | Exporter Function | Description / Schema Format |
|---|---|---|
| `kibana`, `ecs` | `format_for_kibana` | Elastic Common Schema (ECS) format + Kibana Data View NDJSON. |
| `elastic_search`, `es` | `format_for_elasticsearch` | ECS documents paired with action index headers for Elasticsearch `_bulk` ingestion. |
| `grafana`, `loki` | `format_for_grafana` | Grafana Loki JSON stream payload (`streams: [{ stream: { job: "secure-mcp" }, values: [[ts, json]] }]`). |
| `prometheus` | `format_prometheus_metrics` | OpenMetrics text exposition (`mcp_tool_calls_total`, `mcp_tool_lead_time_seconds`). |
| `splunk`, `hec` | `format_for_splunk` | Splunk HTTP Event Collector (HEC) JSON payload with sourcetype `secure_mcp:tool_call`. |
| `phoenix`, `arize` | `format_for_phoenix` | Arize Phoenix / OpenInference OpenTelemetry trace spans with `SPAN_KIND_TOOL`. |

---

### API Methods & Synchronous Wrappers

```python
# Async query methods
await client.get_tool_calls(session_id=..., user_id=..., date=..., query=..., limit=...)
await client.get_system_observability(...)
await client.get_observability(platform="grafana", ...)
await client.push_to(platform="loki", endpoint_url="https://loki/api/v1/push", api_key="...")

# Synchronous convenience wrappers
client.get_tool_calls_sync(...)
client.get_system_observability_sync(...)
client.get_observability_sync(platform="splunk", ...)
client.push_to_sync(platform="splunk", endpoint_url="...", api_key="...")
```

---

### CLI Interface Specification

```bash
uv run python src/observability_client.py [SOURCE_OPTIONS] [FILTER_OPTIONS] [OUTPUT_OPTIONS]
```

#### Example Commands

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

## 6. Module Reference: TLS & Security Suite (`src/tls_utils.py`)

`tls_utils.py` centralizes cryptographic trust, certificate validation, and TLS configuration across all client transports and datastore drivers.

### CA Certificate Bundle Resolution

The function `resolve_ca_certs_path(explicit_ca_certs: Optional[str] = None) -> Optional[str]` inspects the following candidates in order:
1. `explicit_ca_certs` argument passed programmatically or via `--ca-certs`.
2. `TLS_CA_CERTS` environment variable.
3. `SSL_CERT_FILE` environment variable.
4. `REQUESTS_CA_BUNDLE` environment variable.
5. `VAULT_CACERT` environment variable.

### mTLS Client Certificate Resolution

The function `resolve_client_cert_pair(certfile: Optional[str] = None, keyfile: Optional[str] = None) -> Optional[Tuple[str, str]]` resolves client certificates from:
- Explicit arguments `certfile` and `keyfile`.
- `TLS_CLIENT_CERT` and `TLS_CLIENT_KEY` environment variables.

### SSLContext & HTTPX Verify Resolvers

#### `build_ssl_context(...) -> ssl.SSLContext`
Constructs an `ssl.SSLContext` configured with:
- Minimum protocol version: `ssl.TLSVersion.TLSv1_2`.
- Custom CA bundle loaded via `ctx.load_verify_locations()`.
- Client certificate and private key chain loaded via `ctx.load_cert_chain()` for mTLS.
- If `verify=False` or `TLS_SKIP_VERIFY=true`, sets `check_hostname = False` and `verify_mode = ssl.CERT_NONE`.

#### `resolve_httpx_verify(...) -> Union[bool, str, ssl.SSLContext]`
Returns an `httpx`-compatible `verify` parameter honoring environment variables, CA paths, and mTLS client certificates.

### Connection String & URL TLS Enrichment

When TLS options or CA certificates are configured, connection URLs must be adjusted to ensure drivers (e.g. `psycopg`, `redis-py`, `pymongo`) initiate TLS handshakes and verify certificates properly.

#### `enrich_redis_tls_url(url: str, ...) -> str`
- Normalizes `valkey://` and `valkeys://` schemes to `redis://` and `rediss://`.
- Injects query parameters:
  `?ssl_cert_reqs=required&ssl_ca_certs=/path/to/ca.pem&ssl_certfile=...&ssl_keyfile=...`.

#### `enrich_postgres_tls_dsn(dsn: str, ...) -> str`
- Injects PostgreSQL parameters:
  `?sslmode=verify-full&sslrootcert=/path/to/ca.pem&sslcert=...&sslkey=...`.

#### `enrich_mongo_tls_uri(uri: str, ...) -> str`
- Injects MongoDB parameters:
  `?tls=true&tlsCAFile=/path/to/ca.pem&tlsCertificateKeyFile=...`.

---

## 7. Tool Definition Canonical Schema Specification

Every tool registered within the Secure MCP ecosystem conforms to a structured 9-block JSON schema.

### Schema Blocks Overview

| Block | Purpose |
|---|---|
| `identity` | Tool identity, name, version, semantic tags, author, category, and group. |
| `connection` | Upstream API connection details (HTTP method, base URL, path, headers, query params). |
| `data` | Dynamic request payload structure and parameter mapping. |
| `schema_control`| Input parameter schema validation (JSON Schema format) and response transformation. |
| `errors` | Declarative mapping of status codes or error codes to human-readable explanations. |
| `throttling` | Client-side rate limiting and concurrency throttling rules. |
| `rate_limiting` | Upstream API quota and bucket specifications. |
| `annotations` | Model hints, safety hints (`readOnlyHint`, `consequential`), and user display metadata. |
| `idempotency` | Idempotent execution controls and caching parameters. |

---

### Field-by-Field Reference

#### `identity`
- `name` (`str`, required): Unique tool identifier matching regex `^[A-Za-z0-9_.-]+$`.
- `description` (`str`): Clear, model-facing summary of tool functionality.
- `version` (`str`): Semantic version string (e.g., `"1.0.0"`).
- `tags` (`str`): Normalized comma-separated tags (e.g., `"accounts,core-banking,read"`).
- `group` (`str`): Logical namespace or product domain (e.g., `"banking"`).
- `category` (`str`): Functional category (e.g., `"accounts"`).
- `author` (`str`): Author or owning team.
- `editor` (`str`): Last entity to modify the tool definition.

#### `connection`
- `method` (`str`): HTTP method: `GET`, `POST`, `PUT`, `PATCH`, `DELETE`.
- `url` (`str`): Absolute endpoint URL or path template (e.g., `https://api.bank.com/v1/accounts/{account_id}/balance`).
- `headers` (`dict`): Static or templated HTTP headers.
- `timeout_seconds` (`float`): Request timeout in seconds.
- `auth_type` (`str`): Authentication facade type (`"bearer"`, `"oauth2"`, `"basic"`, `"vault"`).

#### `data`
- `body` (`dict` or `list`): JSON payload template with `{placeholder}` substitution.
- `params` (`dict`): Query parameters template.

#### `schema_control`
- `parameters` (`dict`): Standard JSON Schema defining tool inputs.
- `response_transformation` (`dict`): Optional JMESPath / JSONPath extraction rules.

#### `errors`
- Key-value mapping of status codes (`"400"`, `"404"`, `"500"`) or domain codes (`"INSUFFICIENT_FUNDS"`) to descriptive error messages with placeholder substitution.

---

### Complete Tool JSON Example

Below is a complete, production-grade tool definition for checking bank account balances:

```json
{
  "identity": {
    "name": "get_account_balance",
    "description": "Retrieves the real-time available and ledger balance for a given bank account ID.",
    "version": "1.0.0",
    "tags": "banking,accounts,balance,read",
    "group": "core_banking",
    "category": "accounts",
    "author": "FinTech Core Platform",
    "editor": "ReleaseBot"
  },
  "connection": {
    "method": "GET",
    "url": "https://api.bank.internal/v1/accounts/{account_id}/balance",
    "headers": {
      "Accept": "application/json",
      "X-Service-Client": "secure-mcp-gateway"
    },
    "timeout_seconds": 15.0,
    "auth_type": "oauth2"
  },
  "data": {
    "params": {
      "include_pending": "{include_pending}"
    }
  },
  "schema_control": {
    "parameters": {
      "type": "object",
      "required": ["account_id"],
      "properties": {
        "account_id": {
          "type": "string",
          "description": "The unique IBAN or internal account identifier."
        },
        "include_pending": {
          "type": "boolean",
          "default": false,
          "description": "Whether to include uncleared pending transactions in available balance."
        }
      }
    }
  },
  "errors": {
    "400": "Bad Request: The provided account_id format is invalid.",
    "401": "Unauthorized: Service credentials invalid or expired.",
    "403": "Forbidden: Caller does not have permission to view balance for account {account_id}.",
    "404": "Not Found: Account {account_id} does not exist in the ledger.",
    "429": "Rate Limit Exceeded: Upstream banking core rate limit encountered.",
    "500": "Internal Ledger Error: The upstream banking core failed to return balance.",
    "503": "Core Banking Offline: The ledger is undergoing scheduled maintenance."
  },
  "throttling": {
    "max_concurrent_calls": 20
  },
  "rate_limiting": {
    "calls_per_minute": 120
  },
  "annotations": {
    "readOnlyHint": true,
    "consequential": false,
    "userFacing": true
  },
  "idempotency": {
    "is_idempotent": true,
    "cache_ttl_seconds": 30
  }
}
```

---

## 8. End-to-End Cookbooks

### Cookbook 1: Local Subprocess Development with Stdio & Mock Server

During local development or testing, you can execute the server directly as a subprocess over `stdio` without starting an HTTP daemon or configuring ports:

```python
import asyncio
from mcp_client import SecureMCPClient

async def run_local_mock():
    # Spawns 'server.py --transport stdio --tools-path ./tools.json --mock-mode'
    async with SecureMCPClient(
        transport="stdio",
        tools_path="./tools.json",
        mock_mode=True
    ) as client:
        # Check MCP server tools
        mcp_tools = await client.list_mcp_tools()
        print(f"Server MCP Tools: {[t['name'] for t in mcp_tools]}")

        # Execute registered tool in mock mode
        result = await client.call_from_config(
            tool_name="get_account_balance",
            inputs={"account_id": "TEST-123"}
        )
        print("Mock execution output:", result)

if __name__ == "__main__":
    asyncio.run(run_local_mock())
```

---

### Cookbook 2: Production HTTPS MCP Server with Mutual TLS (mTLS)

To connect securely to a production MCP server with private CA verification and client certificate authentication:

```python
import asyncio
from mcp_client import SecureMCPClient

async def run_secure_production():
    async with SecureMCPClient(
        url="https://mcp.prod.internal:8443/mcp",
        ca_certs="/etc/ssl/certs/enterprise-ca.pem",
        client_cert="/etc/ssl/certs/client.crt",
        client_key="/etc/ssl/private/client.key",
        headers={"Authorization": "Bearer srv_token_secret"}
    ) as client:
        # Perform health check
        await client.ping()

        # Search for tools
        tools = await client.search_tools(query="kyc verification")
        print("KYC Tools:", tools)

if __name__ == "__main__":
    asyncio.run(run_secure_production())
```

Equivalent CLI command:

```bash
uv run python src/mcp_client.py \
  --url "https://mcp.prod.internal:8443/mcp" \
  --ca-certs /etc/ssl/certs/enterprise-ca.pem \
  --client-cert /etc/ssl/certs/client.crt \
  --client-key /etc/ssl/private/client.key \
  --header "Authorization: Bearer srv_token_secret" \
  search-tools "kyc verification"
```

---

### Cookbook 3: Batch Uploading Tools to PostgreSQL with pgvector Embeddings

Upload a directory of tool JSON definitions into PostgreSQL, normalize tags and error definitions, and generate 1536-dimensional vector embeddings:

```bash
export PGHOST="127.0.0.1"
export PGPORT="5432"
export PGUSER="mcp"
export PGDATABASE="mcp"
export PGPASSWORD="mcp_secret_password"

# Set API key for high-fidelity Gemini embeddings (or leave unset for deterministic fallback)
export GEMINI_API_KEY="AIzaSy..."

# Upload all tools in the library, replacing old entries
uv run python src/tool_registry_client.py \
  --backend postgre \
  upload ./tool_library \
  --replace \
  --standard-http-errors \
  --extra-tags "production,v1"

# Verify tools are present
uv run python src/tool_registry_client.py --backend postgre list
```

---

### Cookbook 4: Dynamic Agent Discovery & Execution Loop

Demonstrates how an autonomous LLM agent uses `SecureMCPClient` to search for tools dynamically, review parameter schemas, and invoke the tool:

```python
import asyncio
from mcp_client import SecureMCPClient

async def agent_loop(user_task: str):
    async with SecureMCPClient("http://127.0.0.1:8000/mcp") as client:
        # 1. Discover relevant tools semantically
        search_res = await client.search_tools(query=user_task, limit=3)
        tools = search_res.get("tools", [])

        if not tools:
            print("No matching tools found for task.")
            return

        selected_tool = tools[0]
        tool_name = selected_tool["name"]
        print(f"Agent selected tool: {tool_name}")

        # 2. Inspect required inputs from tool schema
        schema = selected_tool.get("schema_control", {}).get("parameters", {})
        required_params = schema.get("required", [])
        print(f"Required parameters: {required_params}")

        # 3. Formulate inputs and execute
        agent_inputs = {"account_id": "FR7630001007941234567890185"}
        execution = await client.call_from_config(
            tool_name=tool_name,
            inputs=agent_inputs,
            gateway_context={"session_id": "agent_session_001"}
        )

        print("Execution Result:", execution)

if __name__ == "__main__":
    asyncio.run(agent_loop("check current balance for French IBAN account"))
```

---

### Cookbook 5: Exporting Telemetry to Grafana Loki & Splunk HEC

Collect execution metrics and push them to monitoring backends on a scheduled cron or pipeline trigger:

#### Push to Grafana Loki

```bash
uv run python src/observability_client.py \
  --url "http://127.0.0.1:8000" \
  --format grafana \
  --push-url "https://loki.internal:3100/loki/api/v1/push" \
  --api-key "loki_auth_token" \
  --ca-cert /etc/ssl/certs/enterprise-ca.pem
```

#### Push to Splunk HTTP Event Collector (HEC)

```bash
uv run python src/observability_client.py \
  --url "http://127.0.0.1:8000" \
  --format splunk \
  --push-url "https://splunk.internal:8088/services/collector/raw" \
  --api-key "splunk-hec-token-uuid" \
  --ca-cert /etc/ssl/certs/enterprise-ca.pem
```

#### Export Prometheus Metrics to Terminal or File

```bash
uv run python src/observability_client.py \
  --url "http://127.0.0.1:8000" \
  --format prometheus > /var/log/secure_mcp_metrics.prom
```
