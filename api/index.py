from collections.abc import Callable, Iterable
from typing import Any
from urllib.parse import parse_qsl, urlencode

from app import app


class VercelPathMiddleware:
    def __init__(self, application: Callable[..., Iterable[bytes]]) -> None:
        self.application = application

    def __call__(
        self,
        environ: dict[str, Any],
        start_response: Callable[..., Any],
    ) -> Iterable[bytes]:
        if environ.get("PATH_INFO") == "/api/index":
            query_items = parse_qsl(environ.get("QUERY_STRING", ""), keep_blank_values=True)
            original_path = None
            remaining_query_items = []
            for key, value in query_items:
                if key == "__vercel_path" and original_path is None:
                    original_path = value
                else:
                    remaining_query_items.append((key, value))

            if original_path is not None:
                environ["PATH_INFO"] = original_path
                environ["QUERY_STRING"] = urlencode(remaining_query_items)

        return self.application(environ, start_response)


app.wsgi_app = VercelPathMiddleware(app.wsgi_app)
