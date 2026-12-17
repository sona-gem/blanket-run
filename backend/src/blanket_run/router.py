"""Minimal URL router for AWS Lambda Function URL payload format v2."""

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import unquote

from blanket_run.errors import METHOD_NOT_ALLOWED, NOT_FOUND, ApiError
from blanket_run.responses import err

RouteHandler = Callable[[dict[str, Any], dict[str, str]], dict[str, Any]]
_PARAM_RE = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")


@dataclass(frozen=True)
class _Route:
    method: str
    pattern: str
    regex: re.Pattern[str]
    handler: RouteHandler


def _compile_pattern(pattern: str) -> re.Pattern[str]:
    parts: list[str] = ["^"]
    last = 0
    for match in _PARAM_RE.finditer(pattern):
        parts.append(re.escape(pattern[last : match.start()]))
        name = match.group(1)
        parts.append(f"(?P<{name}>[^/]+)")
        last = match.end()
    parts.append(re.escape(pattern[last:]))
    parts.append("$")
    return re.compile("".join(parts))


def _normalize_path(raw_path: str) -> str:
    if not raw_path:
        return "/"
    if len(raw_path) > 1 and raw_path.endswith("/"):
        return raw_path.rstrip("/")
    return raw_path


class Router:
    """Lightweight method + path-pattern router for Function URL v2 events."""

    def __init__(self) -> None:
        self._routes: list[_Route] = []

    def register(self, method: str, path_pattern: str, fn: RouteHandler) -> None:
        """Register a route handler for an HTTP method and path pattern."""
        normalized_pattern = _normalize_path(path_pattern)
        self._routes.append(
            _Route(
                method=method.upper(),
                pattern=normalized_pattern,
                regex=_compile_pattern(normalized_pattern),
                handler=fn,
            )
        )

    def dispatch(self, event: dict[str, Any], context: Any = None) -> dict[str, Any]:
        """Match an incoming Function URL v2 event and invoke its handler."""
        del context
        raw_path = _normalize_path(event.get("rawPath") or "/")
        method = event.get("requestContext", {}).get("http", {}).get("method", "GET").upper()

        path_matched = False
        for route in self._routes:
            match = route.regex.match(raw_path)
            if match is None:
                continue
            path_matched = True
            if route.method != method:
                continue

            params = {k: unquote(v) for k, v in match.groupdict().items()}
            try:
                return route.handler(event, params)
            except ApiError as exc:
                return err(exc.code, exc.message, exc.status, **exc.extra)

        if path_matched:
            return err(
                METHOD_NOT_ALLOWED,
                f"Method {method} is not allowed for {raw_path}",
                405,
            )
        return err(NOT_FOUND, f"No route matches {method} {raw_path}", 404)
