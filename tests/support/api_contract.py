"""Check a request a client would send against the route that would answer it.

A client tested against a fake API passes whatever the API has become. This checks each request
against the real app's routes instead: the route must exist for that method and path, and the body
must be what its model accepts.
"""

from __future__ import annotations

import re

from fastapi import FastAPI
from pydantic import TypeAdapter, ValidationError

from support.api_routes import routes_of


class RequestChecker:
    def __init__(self, app: FastAPI, base: str = "/api") -> None:
        self.base = base.rstrip("/")
        self.routes = routes_of(app)

    def check(self, method: str, path: str, body: object | None) -> None:
        """Raise `AssertionError` unless a route answers `method path` and accepts `body`."""
        full = self.base + "/" + path.split("?", 1)[0].lstrip("/")
        for served, route in self.routes:
            if method.upper() not in route.methods or not _matches(served, full):
                continue
            field = route.body_field
            if field is None:
                assert body is None, f"{method} {served} takes no body, and was sent {body!r}"
                return
            try:
                TypeAdapter(field.field_info.annotation).validate_python(body)
            except ValidationError as error:
                raise AssertionError(f"{method} {served} refuses the body: {error}") from None
            return
        raise AssertionError(f"no route answers {method} {full}")


def _matches(served: str, path: str) -> bool:
    literal = re.escape(served).replace(r"\{", "{").replace(r"\}", "}")
    pattern = re.sub(r"\{[^}/]+\}", "[^/]+", literal)
    return re.fullmatch(pattern, path) is not None
