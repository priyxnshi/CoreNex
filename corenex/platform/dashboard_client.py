"""Server-side dashboard transport. Tokens stay in the caller's session."""

import os

import httpx


class APIError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def request(method, path, *, token=None, params=None, body=None):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    base = os.getenv("CORENEX_BACKEND_URL", "http://127.0.0.1:8050").rstrip("/")
    try:
        response = httpx.request(
            method,
            f"{base}/v1/{path}",
            headers=headers,
            params=params,
            json=body,
            timeout=45,
            trust_env=False,
        )
    except httpx.RequestError:
        raise APIError(503, "The CoreNex API is unreachable") from None
    if response.is_error:
        messages = {
            401: "Credentials or session are invalid",
            403: "Your account does not have access",
            409: "That action conflicts with the current account state",
            422: "Check that the fields use the requested formats",
            429: "Request limit reached. Try again later.",
            503: "This service is unavailable. Check deployment status.",
        }
        raise APIError(
            response.status_code,
            messages.get(
                response.status_code, "CoreNex could not complete the request"
            ),
        )
    return response.json() if response.content else {}
