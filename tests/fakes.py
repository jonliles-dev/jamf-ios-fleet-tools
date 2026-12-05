"""A tiny stand-in for requests.Session so tests never touch the network."""

import json


class FakeResponse:
    def __init__(self, status=200, body=None):
        self.status_code = status
        self._body = body if body is not None else {}
        self.content = json.dumps(self._body).encode()

    def json(self):
        return self._body


class FakeSession:
    def __init__(self, pages=None, token_status=200):
        self.calls = []
        self.pages = pages or []
        self.token_status = token_status

    def post(self, url, **kw):
        self.calls.append(("POST", url, kw))
        if url.endswith("/api/oauth/token"):
            return FakeResponse(self.token_status, {"access_token": "tok", "expires_in": 600})
        return FakeResponse(200, {})

    def request(self, method, url, **kw):
        self.calls.append((method, url, kw))
        if method == "GET" and "/mobile-devices/detail" in url:
            page = dict(kw["params"])["page"]
            return FakeResponse(200, {"totalCount": sum(len(p) for p in self.pages), "results": self.pages[page]})
        return FakeResponse(201, {"id": "cmd-1"})


def device(i, os_version, apps=None, name=None):
    return {
        "mobileDeviceId": str(i),
        "general": {"displayName": name or f"device-{i}", "osVersion": os_version, "managementId": f"mgmt-{i}"},
        "applications": [
            {"identifier": b, "name": b.split(".")[-1], "shortVersion": v, "version": v} for b, v in (apps or {}).items()
        ],
    }
