"""Authenticated, fixed-upstream BFF proxy for the private LangGraph API."""

from __future__ import annotations

from collections.abc import AsyncIterator, Mapping

import httpx
from fastapi import APIRouter, HTTPException, Request, Response, status
from starlette.background import BackgroundTask
from starlette.responses import StreamingResponse

from src.config import settings
from src.security.data_protection import enforce_graph_body_policy
from src.security.dependencies import AuthenticatedPrincipal
from src.security.graph_headers import build_private_graph_headers
from src.security.internal_context import InternalContextError
from src.security.principal import Principal, Role

router = APIRouter()

_METHODS_BY_ROOT = {
    "info": {"GET"},
    "assistants": {"GET", "POST"},
    "threads": {"GET", "POST", "PATCH", "DELETE"},
    "runs": {"GET", "POST", "PATCH", "DELETE"},
}
_REQUEST_HEADERS = {"accept", "content-type", "last-event-id"}
_RESPONSE_HEADERS = {
    "cache-control",
    "content-disposition",
    "content-type",
    "etag",
    "last-modified",
    "retry-after",
}


def validate_graph_path(path: str, method: str) -> str:
    """Return a normalized allowlisted graph path or reject it."""

    segments = path.split("/")
    if (
        not path
        or any(not part or part in {".", ".."} or "\\" in part or ":" in part for part in segments)
        or segments[0] not in _METHODS_BY_ROOT
        or method.upper() not in _METHODS_BY_ROOT[segments[0]]
    ):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    if segments[0] == "assistants" and method.upper() == "POST":
        if segments != ["assistants", "search"]:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    return "/".join(segments)


def safe_browser_headers(headers: Mapping[str, str]) -> dict[str, str]:
    """Copy protocol headers without forwarding browser credentials or cookies."""

    return {name: value for name, value in headers.items() if name.lower() in _REQUEST_HEADERS}


def authorize_graph_request(path: str, method: str, principal: Principal) -> None:
    """Enforce the BFF's role/action matrix before reaching the private graph."""

    root = path.split("/", 1)[0]
    action = method.upper()
    is_step_up = principal.has_fresh_step_up(
        accepted_values=settings.workforce_step_up_values,
        max_age_seconds=settings.workforce_step_up_max_age_seconds,
        clock_skew_seconds=settings.oidc_clock_skew_seconds,
    )
    if root in {"threads", "runs"} and action in {"PATCH", "DELETE"}:
        if Role.ADMIN not in principal.roles or not is_step_up:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")
    if root == "runs" and action == "POST" and principal.is_workforce:
        if not principal.roles & {Role.FRAUD_ANALYST, Role.ADMIN} or not is_step_up:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")


async def _bounded_body(request: Request) -> bytes:
    declared = request.headers.get("content-length")
    if declared:
        try:
            if int(declared) > settings.bff_max_request_body_bytes:
                raise HTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail="Request body is too large",
                )
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid Content-Length",
            ) from exc
    body = await request.body()
    if len(body) > settings.bff_max_request_body_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Request body is too large",
        )
    return body


async def _close_upstream(response: httpx.Response) -> None:
    await response.aclose()


def _stream(response: httpx.Response) -> AsyncIterator[bytes]:
    return response.aiter_raw()


@router.api_route(
    "/{graph_path:path}",
    methods=["GET", "POST", "PATCH", "DELETE"],
)
async def proxy_graph_request(
    graph_path: str,
    request: Request,
    principal: AuthenticatedPrincipal,
) -> Response:
    """Forward an authenticated request without forwarding browser credentials."""

    normalized = validate_graph_path(graph_path, request.method)
    authorize_graph_request(normalized, request.method, principal)
    body = enforce_graph_body_policy(
        await _bounded_body(request),
        request.headers.get("content-type"),
    )
    try:
        internal_headers = build_private_graph_headers(principal)
    except InternalContextError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Private graph authentication is unavailable",
        ) from exc
    safe_headers = safe_browser_headers(request.headers)
    safe_headers.update(internal_headers)
    client: httpx.AsyncClient = request.app.state.graph_client
    upstream_request = client.build_request(
        request.method,
        f"/{normalized}",
        params=request.query_params,
        headers=safe_headers,
        content=body,
    )
    try:
        upstream = await client.send(upstream_request, stream=True)
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Private graph is unavailable",
        ) from exc
    response_headers = {
        name: value for name, value in upstream.headers.items() if name.lower() in _RESPONSE_HEADERS
    }
    return StreamingResponse(
        _stream(upstream),
        status_code=upstream.status_code,
        headers=response_headers,
        background=BackgroundTask(_close_upstream, upstream),
    )
