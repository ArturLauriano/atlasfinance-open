from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Any, Iterable
from urllib.parse import urlparse

import requests


DEFAULT_CONNECTOR_USER_AGENT = "AtlasFinance/1.0 (+https://github.com)"


@dataclass(frozen=True, slots=True)
class RetryPolicy:
    max_attempts: int = 1
    backoff_seconds: float = 0.0
    retry_status_codes: tuple[int, ...] = (429, 500, 502, 503, 504)
    retry_on_exceptions: bool = True

    def status_codes_set(self) -> set[int]:
        return {int(code) for code in self.retry_status_codes}


class ConnectorHttpClient:
    def __init__(
        self,
        *,
        provider: str,
        session: requests.Session | None = None,
        logger: logging.Logger | None = None,
        default_timeout: int = 20,
        default_headers: dict[str, str] | None = None,
    ) -> None:
        self.provider = str(provider or "unknown").strip() or "unknown"
        self.session = session or requests.Session()
        self.logger = logger or logging.getLogger(__name__)
        self.default_timeout = max(1, int(default_timeout))
        headers = dict(default_headers or {})
        headers.setdefault("User-Agent", DEFAULT_CONNECTOR_USER_AGENT)
        self.default_headers = headers

    def get(
        self,
        url: str,
        *,
        operation: str,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        timeout: int | None = None,
        allow_redirects: bool | None = None,
        retry_policy: RetryPolicy | None = None,
    ) -> requests.Response:
        return self.request(
            "GET",
            url,
            operation=operation,
            params=params,
            headers=headers,
            timeout=timeout,
            allow_redirects=allow_redirects,
            retry_policy=retry_policy,
        )

    def post(
        self,
        url: str,
        *,
        operation: str,
        params: dict[str, Any] | None = None,
        json: Any = None,
        data: Any = None,
        headers: dict[str, str] | None = None,
        timeout: int | None = None,
        allow_redirects: bool | None = None,
        retry_policy: RetryPolicy | None = None,
    ) -> requests.Response:
        return self.request(
            "POST",
            url,
            operation=operation,
            params=params,
            json=json,
            data=data,
            headers=headers,
            timeout=timeout,
            allow_redirects=allow_redirects,
            retry_policy=retry_policy,
        )

    def request_json(
        self,
        method: str,
        url: str,
        *,
        operation: str,
        params: dict[str, Any] | None = None,
        json: Any = None,
        data: Any = None,
        headers: dict[str, str] | None = None,
        timeout: int | None = None,
        allow_redirects: bool | None = None,
        retry_policy: RetryPolicy | None = None,
    ) -> Any:
        response = self.request(
            method,
            url,
            operation=operation,
            params=params,
            json=json,
            data=data,
            headers=headers,
            timeout=timeout,
            allow_redirects=allow_redirects,
            retry_policy=retry_policy,
        )
        response.raise_for_status()
        return response.json()

    def request(
        self,
        method: str,
        url: str,
        *,
        operation: str,
        params: dict[str, Any] | None = None,
        json: Any = None,
        data: Any = None,
        headers: dict[str, str] | None = None,
        timeout: int | None = None,
        allow_redirects: bool | None = None,
        retry_policy: RetryPolicy | None = None,
    ) -> requests.Response:
        method_norm = str(method or "GET").strip().upper() or "GET"
        op = str(operation or "request").strip() or "request"
        timeout_value = self.default_timeout if timeout is None else max(1, int(timeout))
        retry = retry_policy or RetryPolicy()
        status_retry_set = retry.status_codes_set()
        attempts = max(1, int(retry.max_attempts))
        merged_headers = {**self.default_headers, **(headers or {})}
        url_path = urlparse(url).path or "-"

        last_exc: Exception | None = None
        for attempt in range(1, attempts + 1):
            started = time.perf_counter()
            try:
                response = self._dispatch(
                    method_norm,
                    url,
                    params=params,
                    json=json,
                    data=data,
                    headers=merged_headers,
                    timeout=timeout_value,
                    allow_redirects=allow_redirects,
                )
                latency_ms = int((time.perf_counter() - started) * 1000)
                status_code = int(getattr(response, "status_code", 0) or 0)

                if status_code in status_retry_set and attempt < attempts:
                    self._log(
                        logging.WARNING,
                        "connector_http_retry_status",
                        operation=op,
                        method=method_norm,
                        path=url_path,
                        status_code=status_code,
                        latency_ms=latency_ms,
                        attempt=attempt,
                        max_attempts=attempts,
                    )
                    self._sleep_backoff(retry, attempt)
                    continue

                self._log(
                    logging.INFO,
                    "connector_http_request",
                    operation=op,
                    method=method_norm,
                    path=url_path,
                    status_code=status_code,
                    latency_ms=latency_ms,
                    attempt=attempt,
                    max_attempts=attempts,
                )
                return response
            except Exception as exc:
                last_exc = exc
                latency_ms = int((time.perf_counter() - started) * 1000)
                should_retry = retry.retry_on_exceptions and attempt < attempts
                self._log(
                    logging.WARNING if should_retry else logging.ERROR,
                    "connector_http_retry_exception" if should_retry else "connector_http_error",
                    operation=op,
                    method=method_norm,
                    path=url_path,
                    status_code="-",
                    latency_ms=latency_ms,
                    attempt=attempt,
                    max_attempts=attempts,
                    error=str(exc),
                )
                if should_retry:
                    self._sleep_backoff(retry, attempt)
                    continue
                raise

        if last_exc is not None:
            raise last_exc
        raise RuntimeError("ConnectorHttpClient request failed without response.")

    def _dispatch(
        self,
        method: str,
        url: str,
        *,
        params: dict[str, Any] | None,
        json: Any,
        data: Any,
        headers: dict[str, str],
        timeout: int,
        allow_redirects: bool | None,
    ) -> requests.Response:
        kwargs: dict[str, Any] = {
            "headers": headers,
            "timeout": timeout,
        }
        if params is not None:
            kwargs["params"] = params
        if json is not None:
            kwargs["json"] = json
        if data is not None:
            kwargs["data"] = data
        if allow_redirects is not None:
            kwargs["allow_redirects"] = allow_redirects

        method_fn = getattr(self.session, method.lower(), None)
        if callable(method_fn):
            return method_fn(url, **kwargs)
        return self.session.request(method, url, **kwargs)

    def _sleep_backoff(self, retry: RetryPolicy, attempt: int) -> None:
        if retry.backoff_seconds <= 0:
            return
        time.sleep(float(retry.backoff_seconds) * max(1, int(attempt)))

    def _log(
        self,
        level: int,
        event: str,
        *,
        operation: str,
        method: str,
        path: str,
        status_code: int | str,
        latency_ms: int,
        attempt: int,
        max_attempts: int,
        error: str | None = None,
    ) -> None:
        extra = {
            "provider": self.provider,
            "operation": operation,
            "method": method,
            "path": path,
            "status_code": status_code,
            "latency_ms": latency_ms,
            "attempt": attempt,
            "max_attempts": max_attempts,
        }
        if error:
            extra["error"] = error
        self.logger.log(level, event, extra=extra)


def merge_headers(*header_sets: dict[str, str] | None) -> dict[str, str]:
    out: dict[str, str] = {}
    for headers in header_sets:
        if not headers:
            continue
        out.update({str(k): str(v) for k, v in headers.items()})
    return out


def to_status_retry_codes(values: Iterable[int]) -> tuple[int, ...]:
    return tuple(int(value) for value in values)
