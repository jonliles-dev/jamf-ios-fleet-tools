"""Minimal Jamf Pro API client: OAuth client-credentials auth plus the few calls this tool needs."""

from __future__ import annotations

import os
import time
from typing import Any, Dict, Iterable, Iterator, List, Optional

import requests

DEFAULT_SECTIONS = ("GENERAL", "APPLICATIONS")


class JamfError(RuntimeError):
    """Raised for configuration problems and unexpected API responses."""


class JamfClient:
    def __init__(
        self,
        base_url: str,
        client_id: str,
        client_secret: str,
        session: Optional[requests.Session] = None,
        timeout: float = 30.0,
    ):
        if not base_url:
            raise JamfError("JAMF_URL is not set (example: https://yourorg.jamfcloud.com)")
        if not client_id or not client_secret:
            raise JamfError("JAMF_CLIENT_ID and JAMF_CLIENT_SECRET must be set")
        self.base_url = base_url.rstrip("/")
        self._client_id = client_id
        self._client_secret = client_secret
        self.session = session or requests.Session()
        self.timeout = timeout
        self._token: Optional[str] = None
        self._token_expires_at = 0.0

    @classmethod
    def from_env(cls, session: Optional[requests.Session] = None) -> "JamfClient":
        return cls(
            os.environ.get("JAMF_URL", ""),
            os.environ.get("JAMF_CLIENT_ID", ""),
            os.environ.get("JAMF_CLIENT_SECRET", ""),
            session=session,
        )

    # -- auth -------------------------------------------------------------
    def _ensure_token(self) -> str:
        if self._token and time.time() < self._token_expires_at - 30:
            return self._token
        resp = self.session.post(
            f"{self.base_url}/api/oauth/token",
            data={
                "grant_type": "client_credentials",
                "client_id": self._client_id,
                "client_secret": self._client_secret,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            timeout=self.timeout,
        )
        if resp.status_code != 200:
            raise JamfError(f"Token request failed with HTTP {resp.status_code}")
        body = resp.json()
        self._token = body["access_token"]
        self._token_expires_at = time.time() + float(body.get("expires_in", 300))
        return self._token

    def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        headers = {"Authorization": f"Bearer {self._ensure_token()}", "Accept": "application/json"}
        resp = self.session.request(
            method, f"{self.base_url}{path}", headers=headers, timeout=self.timeout, **kwargs
        )
        if resp.status_code >= 400:
            raise JamfError(f"{method} {path} failed with HTTP {resp.status_code}")
        return resp.json() if resp.content else {}

    # -- inventory --------------------------------------------------------
    def iter_mobile_devices(
        self, sections: Iterable[str] = DEFAULT_SECTIONS, page_size: int = 100
    ) -> Iterator[Dict[str, Any]]:
        """Yield every mobile device record, paging through /api/v2/mobile-devices/detail."""
        page = 0
        while True:
            params: List = [("section", s) for s in sections]
            params += [("page", page), ("page-size", page_size), ("exception-handling", "LENIENT")]
            body = self._request("GET", "/api/v2/mobile-devices/detail", params=params)
            results = body.get("results", [])
            yield from results
            page += 1
            if not results or page * page_size >= body.get("totalCount", 0):
                return

    def get_mobile_devices(self, **kwargs: Any) -> List[Dict[str, Any]]:
        return list(self.iter_mobile_devices(**kwargs))

    # -- actions ----------------------------------------------------------
    def post_json(self, path: str, payload: Dict[str, Any]) -> Any:
        return self._request("POST", path, json=payload)
