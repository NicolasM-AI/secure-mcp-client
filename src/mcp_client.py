"""
MCP Client (`mcp_client.py`) for interacting with any exposed function on `server.py`.

Provides:
1. `SecureMCPClient`: An async + sync Python SDK supporting `streamable-http`, `sse`,
   and `stdio` transports, with typed methods for `list_tools`, `filter_tools`,
   `search_tools`, `call_api`, `call_from_config`, `ping`, `list_mcp_tools`, and
   generic `call_tool` dispatch.
2. A CLI (`python3 mcp_client.py ...`) to invoke any exposed server function directly
   from the terminal.
"""

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from fastmcp import Client
import fastmcp.client.transports as _transports
from fastmcp.client.transports import StdioTransport, StreamableHttpTransport

SSETransport = getattr(_transports, "SSETransport", None)

try:
    from tls_utils import _env_truthy, resolve_ca_certs_path, resolve_httpx_verify
except ImportError:
    try:
        from .tls_utils import _env_truthy, resolve_ca_certs_path, resolve_httpx_verify
    except ImportError:
        _env_truthy = lambda v: bool(v and str(v).strip().lower() in ("1", "true", "yes", "on"))
        resolve_ca_certs_path = lambda explicit=None: explicit or os.getenv("TLS_CA_CERTS") or os.getenv("SSL_CERT_FILE")
        resolve_httpx_verify = None

CURRENT_DIR = Path(__file__).resolve().parent
DEFAULT_SERVER_SCRIPT = CURRENT_DIR / "server.py"
DEFAULT_HTTP_URL = "http://127.0.0.1:8000/mcp"


def unwrap_mcp_result(result: Any) -> Any:
    """Extracts the Python dictionary/value returned by a FastMCP `call_tool` call."""
    if isinstance(result, (dict, list, str, int, float, bool)) or result is None:
        return result

    content = getattr(result, "content", None) or []
    for block in content:
        text = getattr(block, "text", None)
        if text is not None:
            try:
                return json.loads(text)
            except ValueError:
                return text

    structured = getattr(result, "structured_content", None)
    if isinstance(structured, dict):
        if list(structured.keys()) == ["result"]:
            return structured["result"]
        return structured

    data = getattr(result, "data", None)
    if data is not None:
        return data

    return result


def _parse_json_or_string(raw: Optional[str]) -> Any:
    """Parses a JSON CLI argument (or loads a JSON file if prefixed with `@`)."""
    if raw is None:
        return None
    trimmed = raw.strip()
    if trimmed.startswith("@"):
        file_path = trimmed[1:].strip()
        with open(file_path, "r", encoding="utf-8") as f:
            return json.load(f)
    try:
        return json.loads(trimmed)
    except ValueError:
        return raw


class SecureMCPClient:
    """
    Client for calling any MCP tool exposed by `server.py` over Streamable HTTP, SSE, or stdio.

    Can be used either as a persistent async context manager:
        async with SecureMCPClient("http://127.0.0.1:8000/mcp") as client:
            tools = await client.list_tools(limit=10)

    Or via one-shot async / synchronous calls:
        client = SecureMCPClient(transport="stdio", tools_path="../test_tool_library", mock_mode=True)
        tools = client.list_tools_sync(limit=5)
    """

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
    ) -> None:
        self.url = url or os.getenv("MCP_SERVER_URL")
        self.headers = dict(headers) if headers else None
        self.verify = verify
        self.ca_certs = ca_certs
        self.client_cert = client_cert
        self.client_key = client_key
        self.server_script = str(server_script)
        self.server_config = server_config
        self.tools_path = tools_path
        self.mock_mode = mock_mode
        self.server_args = list(server_args) if server_args else []
        self.env = dict(env) if env is not None else None
        self.python_executable = python_executable

        if transport:
            self.transport_type = transport.strip().lower()
        elif self.url:
            self.transport_type = "sse" if self.url.rstrip("/").endswith("/sse") else "streamable-http"
        elif server_config or tools_path or server_args or mock_mode:
            self.transport_type = "stdio"
        else:
            self.url = DEFAULT_HTTP_URL
            self.transport_type = "streamable-http"

        self._active_client: Optional[Client] = None

    def _resolve_verify(self) -> Any:
        if resolve_httpx_verify is not None:
            return resolve_httpx_verify(
                self.verify,
                ca_certs=self.ca_certs,
                client_cert=self.client_cert,
                client_key=self.client_key,
            )
        if self.verify is not None:
            return self.verify
        if _env_truthy(os.getenv("TLS_SKIP_VERIFY")):
            return False
        ca = resolve_ca_certs_path(self.ca_certs)
        if ca:
            return ca
        return True

    def _build_client(self) -> Client:
        if self.transport_type == "stdio":
            args: List[str] = [self.server_script, "--transport", "stdio"]
            if self.server_config:
                args.extend(["--server-config", self.server_config])
            if self.tools_path:
                args.extend(["--tools-path", self.tools_path])
            if self.mock_mode:
                args.append("--mock-mode")
            args.extend(self.server_args)

            stdio_kwargs: Dict[str, Any] = {
                "command": self.python_executable,
                "args": args,
                "keep_alive": False,
            }
            if self.env is not None:
                stdio_kwargs["env"] = self.env
            return Client(StdioTransport(**stdio_kwargs))

        target_url = self.url or DEFAULT_HTTP_URL
        verify_arg = (
            self._resolve_verify()
            if (target_url.startswith("https://") or self.verify is not None or self.ca_certs)
            else None
        )

        if self.transport_type == "sse":
            if SSETransport is not None:
                sse_kwargs: Dict[str, Any] = {"url": target_url}
                if self.headers:
                    sse_kwargs["headers"] = self.headers
                if verify_arg is not None:
                    import inspect
                    if "verify" in inspect.signature(SSETransport.__init__).parameters:
                        sse_kwargs["verify"] = verify_arg
                    else:
                        import httpx
                        sse_kwargs["httpx_client_factory"] = lambda **kw: httpx.AsyncClient(verify=verify_arg, **kw)
                return Client(SSETransport(**sse_kwargs))
            return Client(target_url)

        if self.transport_type in ("streamable-http", "http"):
            http_kwargs: Dict[str, Any] = {"url": target_url}
            if self.headers:
                http_kwargs["headers"] = self.headers
            if verify_arg is not None:
                import inspect
                if "verify" in inspect.signature(StreamableHttpTransport.__init__).parameters:
                    http_kwargs["verify"] = verify_arg
                else:
                    import httpx
                    http_kwargs["httpx_client_factory"] = lambda **kw: httpx.AsyncClient(verify=verify_arg, **kw)
            return Client(StreamableHttpTransport(**http_kwargs))

        raise ValueError(
            f"Unsupported transport '{self.transport_type}'. Expected 'streamable-http', 'sse', or 'stdio'."
        )

    async def __aenter__(self) -> "SecureMCPClient":
        if self._active_client is None:
            self._active_client = self._build_client()
            await self._active_client.__aenter__()
        return self

    async def __aexit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        if self._active_client is not None:
            try:
                await self._active_client.__aexit__(exc_type, exc_val, exc_tb)
            finally:
                self._active_client = None

    # ------------------------------------------------------------------
    # Core MCP protocol & generic invocation methods
    # ------------------------------------------------------------------
    async def ping(self) -> bool:
        """Pings the MCP server to verify connectivity."""
        try:
            if self._active_client is not None:
                await self._active_client.ping()
                return True
            async with self._build_client() as client:
                await client.ping()
                return True
        except Exception as e:
            if "Method not found" in str(e) or getattr(e, "code", None) == -32601:
                await self.list_mcp_tools()
                return True
            raise

    async def list_mcp_tools(self) -> List[Dict[str, Any]]:
        """Lists the MCP protocol tools exposed directly by `server.py`."""
        if self._active_client is not None:
            tools = await self._active_client.list_tools()
        else:
            async with self._build_client() as client:
                tools = await client.list_tools()
        return [
            {
                "name": t.name,
                "description": getattr(t, "description", "") or "",
                "inputSchema": getattr(t, "input_schema", None) or getattr(t, "inputSchema", {}) or {},
            }
            for t in tools
        ]

    async def call_tool(
        self,
        name: str,
        arguments: Optional[Dict[str, Any]] = None,
    ) -> Any:
        """Calls any MCP tool exposed on `server.py` by name with arbitrary arguments."""
        clean_args = {k: v for k, v in (arguments or {}).items() if v is not None}
        if self._active_client is not None:
            raw = await self._active_client.call_tool(name, clean_args)
            return unwrap_mcp_result(raw)
        async with self._build_client() as client:
            raw = await client.call_tool(name, clean_args)
            return unwrap_mcp_result(raw)

    # ------------------------------------------------------------------
    # Typed wrappers for all `server.py` exposed functions
    # ------------------------------------------------------------------
    async def list_tools(
        self,
        limit: Optional[int] = None,
        offset: int = 0,
    ) -> Dict[str, Any]:
        """Calls `list_tools` to retrieve registered API tools from the server's ToolRegistry."""
        return await self.call_tool(
            "list_tools",
            {"limit": limit, "offset": offset},
        )

    async def filter_tools(
        self,
        name: Optional[str] = None,
        auth: Optional[bool] = None,
        params: Optional[List[str]] = None,
        annotations: Optional[Dict[str, Any]] = None,
        limit: Optional[int] = None,
        offset: int = 0,
    ) -> Dict[str, Any]:
        """Calls `filter_tools` to filter registered API tools by metadata and annotations."""
        return await self.call_tool(
            "filter_tools",
            {
                "name": name,
                "auth": auth,
                "params": params,
                "annotations": annotations,
                "limit": limit,
                "offset": offset,
            },
        )

    async def search_tools(
        self,
        query: Optional[str] = None,
        limit: int = 10,
        offset: int = 0,
        name: Optional[str] = None,
        tags: Optional[Union[str, List[str]]] = None,
        method: Optional[str] = None,
        category: Optional[str] = None,
        group: Optional[str] = None,
        author: Optional[str] = None,
        editor: Optional[str] = None,
        version: Optional[str] = None,
        block: Optional[str] = None,
        blocks: Optional[List[str]] = None,
        **keys: Any,
    ) -> Dict[str, Any]:
        """Calls `search_tools` to search registered API tools via text/semantic similarity or keys."""
        args: Dict[str, Any] = {
            "limit": limit,
            "offset": offset,
        }
        if query is not None:
            args["query"] = query
        if name is not None:
            args["name"] = name
        if tags is not None:
            args["tags"] = tags
        if method is not None:
            args["method"] = method
        if category is not None:
            args["category"] = category
        if group is not None:
            args["group"] = group
        if author is not None:
            args["author"] = author
        if editor is not None:
            args["editor"] = editor
        if version is not None:
            args["version"] = version
        if block is not None:
            args["block"] = block
        if blocks is not None:
            args["blocks"] = list(blocks)
        args.update(keys)
        return await self.call_tool("search_tools", args)

    search = search_tools

    async def call_api(
        self,
        method: str,
        url: str,
        headers: Optional[Dict[str, str]] = None,
        params: Optional[Dict[str, Any]] = None,
        body: Optional[Union[Dict[str, Any], List[Any]]] = None,
        auth_config: Optional[Dict[str, str]] = None,
        gateway_context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Calls `call_api` on `server.py` to execute an arbitrary HTTP API request."""
        return await self.call_tool(
            "call_api",
            {
                "method": method,
                "url": url,
                "headers": headers,
                "params": params,
                "body": body,
                "auth_config": auth_config,
                "gateway_context": gateway_context,
            },
        )

    async def call_from_config(
        self,
        tool_name: Optional[str] = None,
        inputs: Optional[Dict[str, Any]] = None,
        config: Optional[Union[Dict[str, Any], str, List[Any]]] = None,
        gateway_context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Calls `call_from_config` on `server.py` to execute a tool by `tool_name`
        from the server's loaded ToolRegistry or from a provided `config`.
        """
        return await self.call_tool(
            "call_from_config",
            {
                "config": config,
                "inputs": inputs,
                "tool_name": tool_name,
                "gateway_context": gateway_context,
            },
        )

    execute_tool = call_from_config

    # ------------------------------------------------------------------
    # Synchronous convenience wrappers
    # ------------------------------------------------------------------
    def ping_sync(self) -> bool:
        return asyncio.run(self.ping())

    def list_mcp_tools_sync(self) -> List[Dict[str, Any]]:
        return asyncio.run(self.list_mcp_tools())

    def call_tool_sync(
        self,
        name: str,
        arguments: Optional[Dict[str, Any]] = None,
    ) -> Any:
        return asyncio.run(self.call_tool(name=name, arguments=arguments))

    def list_tools_sync(
        self,
        limit: Optional[int] = None,
        offset: int = 0,
    ) -> Dict[str, Any]:
        return asyncio.run(self.list_tools(limit=limit, offset=offset))

    def filter_tools_sync(
        self,
        name: Optional[str] = None,
        auth: Optional[bool] = None,
        params: Optional[List[str]] = None,
        annotations: Optional[Dict[str, Any]] = None,
        limit: Optional[int] = None,
        offset: int = 0,
    ) -> Dict[str, Any]:
        return asyncio.run(
            self.filter_tools(
                name=name,
                auth=auth,
                params=params,
                annotations=annotations,
                limit=limit,
                offset=offset,
            )
        )

    def search_tools_sync(
        self,
        query: Optional[str] = None,
        limit: int = 10,
        offset: int = 0,
        name: Optional[str] = None,
        tags: Optional[Union[str, List[str]]] = None,
        method: Optional[str] = None,
        category: Optional[str] = None,
        group: Optional[str] = None,
        author: Optional[str] = None,
        editor: Optional[str] = None,
        version: Optional[str] = None,
        block: Optional[str] = None,
        blocks: Optional[List[str]] = None,
        **keys: Any,
    ) -> Dict[str, Any]:
        return asyncio.run(
            self.search_tools(
                query=query,
                limit=limit,
                offset=offset,
                name=name,
                tags=tags,
                method=method,
                category=category,
                group=group,
                author=author,
                editor=editor,
                version=version,
                block=block,
                blocks=blocks,
                **keys,
            )
        )

    search_sync = search_tools_sync

    def call_api_sync(
        self,
        method: str,
        url: str,
        headers: Optional[Dict[str, str]] = None,
        params: Optional[Dict[str, Any]] = None,
        body: Optional[Union[Dict[str, Any], List[Any]]] = None,
        auth_config: Optional[Dict[str, str]] = None,
        gateway_context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        return asyncio.run(
            self.call_api(
                method=method,
                url=url,
                headers=headers,
                params=params,
                body=body,
                auth_config=auth_config,
                gateway_context=gateway_context,
            )
        )

    def call_from_config_sync(
        self,
        tool_name: Optional[str] = None,
        inputs: Optional[Dict[str, Any]] = None,
        config: Optional[Union[Dict[str, Any], str, List[Any]]] = None,
        gateway_context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        return asyncio.run(
            self.call_from_config(
                tool_name=tool_name,
                inputs=inputs,
                config=config,
                gateway_context=gateway_context,
            )
        )


def build_cli_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="MCP Client CLI for calling any exposed function on server.py."
    )
    parser.add_argument(
        "--url",
        default=None,
        help="MCP server URL for HTTP/SSE (falls back to MCP_SERVER_URL; default: http://127.0.0.1:8000/mcp).",
    )
    parser.add_argument(
        "--transport",
        choices=["streamable-http", "sse", "stdio"],
        default=None,
        help="MCP transport protocol (auto-detected from --url or stdio flags).",
    )
    parser.add_argument(
        "--header",
        action="append",
        default=[],
        help="Optional HTTP header 'Key:Value' for HTTP/SSE transport (repeatable).",
    )
    parser.add_argument(
        "--ca-certs",
        default=None,
        help="Path to CA certificate bundle for TLS verification (defaults to TLS_CA_CERTS / SSL_CERT_FILE).",
    )
    parser.add_argument(
        "--insecure",
        "--skip-verify",
        dest="insecure",
        action="store_true",
        default=False,
        help="Disable TLS certificate verification (defaults to TLS_SKIP_VERIFY).",
    )
    parser.add_argument(
        "--client-cert",
        default=None,
        help="Path to client certificate file for mTLS.",
    )
    parser.add_argument(
        "--client-key",
        default=None,
        help="Path to client private key file for mTLS.",
    )
    parser.add_argument(
        "--server-script",
        default=str(DEFAULT_SERVER_SCRIPT),
        help="Path to server.py when using '--transport stdio'.",
    )
    parser.add_argument(
        "--server-config",
        "-f",
        default=None,
        help="Path to server_config.json when spawning server.py over stdio.",
    )
    parser.add_argument(
        "--tools-path",
        default=None,
        help="Path to tool JSON file or directory when spawning server.py over stdio.",
    )
    parser.add_argument(
        "--mock-mode",
        action="store_true",
        default=False,
        help="Enable --mock-mode when spawning server.py over stdio.",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    # ping
    subparsers.add_parser("ping", help="Ping the MCP server.")

    # mcp-tools
    subparsers.add_parser(
        "mcp-tools",
        help="List the MCP protocol tools exposed directly by server.py.",
    )

    # list-tools
    p_list = subparsers.add_parser(
        "list-tools",
        help="Call `list_tools` on server.py.",
    )
    p_list.add_argument("--limit", type=int, default=None, help="Maximum tools to return.")
    p_list.add_argument("--offset", type=int, default=0, help="Pagination offset.")

    # filter-tools
    p_filter = subparsers.add_parser(
        "filter-tools",
        help="Call `filter_tools` on server.py.",
    )
    p_filter.add_argument("--name", default=None, help="Case-insensitive tool name substring.")
    p_filter.add_argument(
        "--auth",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Filter by presence of configured API key/secret.",
    )
    p_filter.add_argument(
        "--params",
        nargs="+",
        default=None,
        help="Required input parameter names.",
    )
    p_filter.add_argument(
        "--annotations",
        default=None,
        help="JSON dict of annotation key/value pairs to match (or @file.json), e.g. '{\"readOnlyHint\":true}'.",
    )
    p_filter.add_argument("--limit", type=int, default=None, help="Maximum tools to return.")
    p_filter.add_argument("--offset", type=int, default=0, help="Pagination offset.")

    # search-tools
    p_search = subparsers.add_parser(
        "search-tools",
        help="Call `search_tools` on server.py.",
    )
    p_search.add_argument("query", nargs="?", default=None, help="Search query string.")
    p_search.add_argument("--name", default=None, help="Filter by tool identity name.")
    p_search.add_argument("--tags", default=None, help="Filter by comma-separated tags.")
    p_search.add_argument("--method", default=None, help="Filter by HTTP method (GET, POST, etc.).")
    p_search.add_argument("--category", default=None, help="Filter by category.")
    p_search.add_argument("--group", default=None, help="Filter by group.")
    p_search.add_argument("--author", default=None, help="Filter by author.")
    p_search.add_argument("--editor", default=None, help="Filter by editor.")
    p_search.add_argument("--version", default=None, help="Filter by version.")
    p_search.add_argument("--block", default=None, help="Project single block (e.g. connection).")
    p_search.add_argument("--blocks", nargs="+", default=None, help="Project multiple blocks.")
    p_search.add_argument("--limit", type=int, default=10, help="Maximum tools to return.")
    p_search.add_argument("--offset", type=int, default=0, help="Pagination offset.")

    # call-api
    p_api = subparsers.add_parser(
        "call-api",
        help="Call `call_api` on server.py.",
    )
    p_api.add_argument("method", help="HTTP method (GET, POST, PUT, PATCH, DELETE).")
    p_api.add_argument(
        "target_url",
        metavar="url",
        help="Full URL or path relative to server api_base_url.",
    )
    p_api.add_argument("--headers", default=None, help="JSON dict of HTTP headers (or @file.json).")
    p_api.add_argument("--params", default=None, help="JSON dict of query parameters (or @file.json).")
    p_api.add_argument("--body", default=None, help="JSON request body (or @file.json).")
    p_api.add_argument(
        "--auth-config",
        default=None,
        help="JSON auth_config dict, e.g. '{\"type\":\"bearer\",\"key\":\"...\"}'.",
    )

    # call-from-config
    p_cfg = subparsers.add_parser(
        "call-from-config",
        help="Call `call_from_config` on server.py.",
    )
    p_cfg.add_argument("--tool-name", "-t", default=None, help="Target tool name.")
    p_cfg.add_argument(
        "--inputs",
        "-i",
        default=None,
        help="JSON dict of tool input parameters (or @file.json).",
    )
    p_cfg.add_argument(
        "--config",
        "-c",
        default=None,
        help="Optional inline JSON, @file.json, or file/directory path to tool config.",
    )

    # call (generic tool call)
    p_raw = subparsers.add_parser(
        "call",
        help="Call any exposed MCP tool on server.py by name.",
    )
    p_raw.add_argument("tool_name", help="Name of the exposed MCP tool.")
    p_raw.add_argument(
        "--args",
        "-a",
        default=None,
        help="JSON object of arguments to pass to the MCP tool (or @file.json).",
    )

    return parser


async def _run_cli_async(argv: Optional[List[str]] = None) -> Any:
    parser = build_cli_parser()
    args = parser.parse_args(argv)

    headers: Dict[str, str] = {}
    for h in args.header:
        if ":" not in h:
            raise ValueError(f"Invalid --header '{h}'. Expected 'Key:Value' format.")
        k, v = h.split(":", 1)
        headers[k.strip()] = v.strip()

    client = SecureMCPClient(
        url=args.url,
        transport=args.transport,
        headers=headers or None,
        verify=False if args.insecure else None,
        ca_certs=args.ca_certs,
        client_cert=args.client_cert,
        client_key=args.client_key,
        server_script=args.server_script,
        server_config=args.server_config,
        tools_path=args.tools_path,
        mock_mode=args.mock_mode,
    )

    async with client:
        if args.command == "ping":
            return {"ok": await client.ping()}
        if args.command == "mcp-tools":
            return await client.list_mcp_tools()
        if args.command == "list-tools":
            return await client.list_tools(limit=args.limit, offset=args.offset)
        if args.command == "filter-tools":
            return await client.filter_tools(
                name=args.name,
                auth=args.auth,
                params=args.params,
                annotations=_parse_json_or_string(args.annotations),
                limit=args.limit,
                offset=args.offset,
            )
        if args.command == "search-tools":
            return await client.search_tools(
                query=args.query,
                limit=args.limit,
                offset=args.offset,
                name=args.name,
                tags=args.tags,
                method=args.method,
                category=args.category,
                group=args.group,
                author=args.author,
                editor=args.editor,
                version=args.version,
                block=args.block,
                blocks=args.blocks,
            )
        if args.command == "call-api":
            return await client.call_api(
                method=args.method,
                url=args.target_url,
                headers=_parse_json_or_string(args.headers),
                params=_parse_json_or_string(args.params),
                body=_parse_json_or_string(args.body),
                auth_config=_parse_json_or_string(args.auth_config),
            )
        if args.command == "call-from-config":
            cfg_val = _parse_json_or_string(args.config) if args.config else None
            return await client.call_from_config(
                tool_name=args.tool_name,
                inputs=_parse_json_or_string(args.inputs),
                config=cfg_val,
            )
        if args.command == "call":
            parsed_args = _parse_json_or_string(args.args) if args.args else {}
            if not isinstance(parsed_args, dict):
                raise ValueError("--args must decode to a JSON object.")
            return await client.call_tool(args.tool_name, parsed_args)

    raise ValueError(f"Unknown command: {args.command}")


def main(argv: Optional[List[str]] = None) -> None:
    result = asyncio.run(_run_cli_async(argv))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
