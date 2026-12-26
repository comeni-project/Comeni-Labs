"""Every route an app serves, with its full path.

`include_router` leaves an `_IncludedRouter` in `app.routes`, with no `.path` of its own: the
included routes sit under `original_router`, and the prefix given to `include_router` sits on
`include_context`. A scan of `app.routes` alone finds almost nothing, and would pass while
proving nothing, so every caller that walks an app's routes uses this one walker.
"""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.routing import APIRoute


def routes_of(app: FastAPI) -> list[tuple[str, APIRoute]]:
    """`(full path, route)` for every API route, through any depth of included routers."""
    return list(_walk(app.routes, ""))


def _walk(routes, prefix: str):
    for route in routes:
        if isinstance(route, APIRoute):
            yield prefix + route.path, route
        inner = getattr(route, "original_router", None)
        if inner is not None:
            context = getattr(route, "include_context", None)
            yield from _walk(inner.routes, prefix + (getattr(context, "prefix", "") or ""))
