"""Saved files, Google sign-in, and requests to the YouTube Data API. Standard library only."""

from __future__ import annotations

import base64
import contextlib
import fcntl
import hashlib
import http.client
import http.server
import json
import os
import secrets
import socket
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from collections.abc import Callable, Iterator
from pathlib import Path

from video_files import UserError, read_json

CONFIG = Path.home() / ".config/youtube-uploader"
API = "https://www.googleapis.com"
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
SCOPE = "https://www.googleapis.com/auth/youtube.force-ssl"

CHUNK = 8 * 2**20               # part of an upload; must be a multiple of 256 KiB
TIMEOUT = 300                   # seconds for one request
FIRST_WAIT = 2                  # seconds before the first retry, then doubled
LOGIN_TIME = 600                # seconds to approve the sign-in
# socket.timeout is a separate class before Python 3.10.
NETWORK_ERRORS = (urllib.error.URLError, ConnectionError, TimeoutError, socket.timeout, ssl.SSLError,
                  http.client.HTTPException)


class ApiError(Exception):
    def __init__(self, code: int, reason: str, message: str, wait: int = 0):
        super().__init__(f"HTTP {code} {reason}: {message}")
        self.code, self.reason, self.wait = code, reason, wait


# ---------- saved files ----------

def save_json(path: Path, data: dict) -> None:
    """Write completely or not at all, readable only by the user."""
    path.parent.mkdir(parents=True, exist_ok=True)
    CONFIG.chmod(0o700)
    temporary = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=1)
        file.flush()
        os.fsync(file.fileno())
    temporary.replace(path)


@contextlib.contextmanager
def only_one() -> Iterator[None]:
    """Two uploads at the same time could send a video twice."""
    CONFIG.mkdir(parents=True, exist_ok=True)
    with open(CONFIG / "lock", "w", encoding="utf-8") as file:
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise UserError("Another command is changing the channel. Wait until it has finished.") from None
        yield


# ---------- sign-in: loopback address with PKCE ----------

def login() -> None:
    verifier, state = secrets.token_urlsafe(64), secrets.token_urlsafe(24)
    answer: dict[str, str] = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        timeout = 5             # browsers can open connections without using them

        def do_GET(self):
            query = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(self.path).query))
            expected = query.get("state") == state
            if expected:
                answer.update(query)
            self.send_response(200 if expected else 400)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(b"Done. You can close this tab." if expected else b"Not the expected answer.")

        def log_message(self, *args):
            pass

    client = client_key()
    with http.server.HTTPServer(("127.0.0.1", 0), Handler) as server:
        server.timeout = 5
        redirect = f"http://127.0.0.1:{server.server_port}"
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        url = AUTH_URL + "?" + urllib.parse.urlencode({
            "client_id": client["client_id"], "redirect_uri": redirect, "response_type": "code",
            "scope": SCOPE, "state": state, "code_challenge": challenge, "code_challenge_method": "S256",
            "access_type": "offline", "prompt": "consent select_account"})
        print(f"Approve the access in the browser. If no page opens, open this address:\n{url}", flush=True)
        webbrowser.open(url)
        end = time.monotonic() + LOGIN_TIME
        while not answer and time.monotonic() < end:
            server.handle_request()
    if "code" not in answer:
        raise UserError(f"Not signed in: {answer.get('error', 'no approval in time')}")
    save_token(token_request({"grant_type": "authorization_code", "code": answer["code"],
                              "code_verifier": verifier, "redirect_uri": redirect}))


def logout() -> str:
    path = CONFIG / "token.json"
    if not path.is_file():
        return "Not signed in."
    body = urllib.parse.urlencode({"token": read_json(path).get("refresh", "")}).encode()
    note = ""
    try:
        open_url(urllib.request.Request(REVOKE_URL, body)).close()
    except urllib.error.HTTPError as error:
        if error.code != 400:   # 400: Google no longer knows this sign-in
            raise UserError(f"Google didn't withdraw the access (HTTP {error.code}). Try again, or remove it at "
                            "https://myaccount.google.com/permissions") from None
        note = " It was no longer valid."
    path.unlink()
    return "Signed out." + note


def client_key() -> dict:
    path = CONFIG / "client.json"
    if not path.is_file():
        raise UserError(f"No Google key at {path}. Follow references/setup.md.")
    key = read_json(path).get("installed")
    if not isinstance(key, dict) or "client_id" not in key:
        raise UserError(f"{path} is not the key of a 'Desktop app' client. Follow references/setup.md.")
    return key


def token_request(fields: dict[str, str]) -> dict:
    key = client_key()
    body = urllib.parse.urlencode({"client_id": key["client_id"], "client_secret": key.get("client_secret", ""),
                                   **fields}).encode()
    try:
        with open_url(urllib.request.Request(TOKEN_URL, body)) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        try:
            info = json.loads(error.read())
        except ValueError:
            info = {}
        if error.code >= 500:
            raise ApiError(error.code, "sign-in server", "temporary problem at Google") from None
        if info.get("error") == "invalid_grant":
            raise UserError("The sign-in has expired or was withdrawn. Run: login") from None
        raise UserError(f"Google refused the sign-in: {info.get('error', error.code)} "
                        f"{info.get('error_description', '')}") from None


def save_token(answer: dict, refresh: str | None = None) -> None:
    save_json(CONFIG / "token.json", {
        "access": answer["access_token"], "until": time.time() + answer["expires_in"] - 120,
        "refresh": answer.get("refresh_token") or refresh})


def access_token(renew: bool = False) -> str:
    path = CONFIG / "token.json"
    if not path.is_file():
        client_key()
        raise UserError("Not signed in. Run: login")
    token = read_json(path)
    if not {"access", "until", "refresh"} <= set(token):
        raise UserError(f"{path} is damaged. Run: login")
    if renew or time.time() > token["until"]:
        save_token(token_request({"grant_type": "refresh_token", "refresh_token": token["refresh"]}), token["refresh"])
        token = read_json(path)
    return token["access"]


# ---------- requests ----------

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None             # the sign-in must not follow to another address


def open_url(request: urllib.request.Request):
    """Send a request that carries secrets, only to Google (or to this computer, in the tests)."""
    parts = urllib.parse.urlsplit(request.full_url)
    google = parts.scheme == "https" and (parts.hostname or "").endswith(".googleapis.com")
    if not google and parts.hostname != "127.0.0.1":
        raise UserError(f"Refused to send the sign-in to {parts.hostname}")
    return urllib.request.build_opener(NoRedirect).open(request, timeout=TIMEOUT)


def send(method: str, url: str, body: bytes | None = None, headers: dict | None = None, renewed: bool = False):
    """One request. Returns status, headers and content. 308 means that an upload isn't complete."""
    request = urllib.request.Request(
        url, body, {"Authorization": f"Bearer {access_token(renewed)}", **(headers or {})}, method=method)
    try:
        with open_url(request) as response:
            return response.status, response.headers, response.read()
    except urllib.error.HTTPError as error:
        content = error.read()
        if error.code == 308:
            return 308, error.headers, content
        if error.code == 401 and not renewed:
            return send(method, url, body, headers, renewed=True)
        raise api_error(error, content) from None


def api_error(error: urllib.error.HTTPError, content: bytes) -> ApiError:
    wait = error.headers.get("Retry-After") or ""
    seconds = int(wait) if wait.isdigit() else 0
    try:
        info = json.loads(content)["error"]
        reason = (info.get("errors") or [{}])[0].get("reason") or info.get("status", "")
        return ApiError(error.code, reason, info.get("message", ""), seconds)
    except (ValueError, KeyError, TypeError, AttributeError):
        return ApiError(error.code, "", content[:200].decode(errors="replace"), seconds)


def pause(attempt: int, error: Exception) -> None:
    time.sleep(max(FIRST_WAIT * 2**attempt, min(getattr(error, "wait", 0), 60)))


def retrying(action: Callable, attempts: int = 5):
    """Repeat an action that is safe to repeat after network problems and errors of the server."""
    for attempt in range(attempts):
        try:
            return action()
        except (ApiError, *NETWORK_ERRORS) as error:
            if attempt == attempts - 1 or isinstance(error, ApiError) and error.code < 500:
                raise
            pause(attempt, error)


def call(method: str, path: str, params: dict, body: dict | bytes | None = None,
         headers: dict | None = None, repeat: bool = True) -> dict:
    """An API call with a JSON answer. Use repeat=False if a second call would create something twice."""
    url = f"{API}{path}?{urllib.parse.urlencode(params)}"
    if isinstance(body, dict):
        body, headers = json.dumps(body).encode(), {"Content-Type": "application/json; charset=UTF-8"}
    return json.loads(retrying(lambda: send(method, url, body, headers)[2], 5 if repeat else 1) or b"{}")


def pages(resource: str, params: dict) -> Iterator[dict]:
    token = None
    while True:
        answer = call("GET", f"/youtube/v3/{resource}",
                      {**params, "maxResults": 50, **({"pageToken": token} if token else {})})
        yield from answer.get("items", [])
        token = answer.get("nextPageToken")
        if not token:
            return


# ---------- resumable upload ----------

def start_upload(params: dict, details: dict, size: int) -> str:
    """Announce a video and return the address for its content. This doesn't create a video yet."""
    url = f"{API}/upload/youtube/v3/videos?{urllib.parse.urlencode({'uploadType': 'resumable', **params})}"
    headers = {"Content-Type": "application/json; charset=UTF-8", "X-Upload-Content-Length": str(size),
               "X-Upload-Content-Type": "application/octet-stream"}
    return retrying(lambda: send("POST", url, json.dumps(details).encode(), headers))[1]["Location"]


def received_bytes(headers) -> int:
    return int(headers["Range"].split("-")[1]) + 1 if headers.get("Range") else 0


def upload_status(address: str, size: int) -> tuple[int, dict | None]:
    """How many bytes have arrived, and the new video if the upload is complete."""
    code, headers, content = retrying(
        lambda: send("PUT", address, b"", {"Content-Range": f"bytes */{size}"}), attempts=7)
    return (received_bytes(headers), None) if code == 308 else (size, json.loads(content))


def send_file(address: str, path: Path, size: int, offset: int) -> dict:
    """Send the file from an offset, and continue after interruptions. Returns the new video."""
    video, failures = None, 0
    with open(path, "rb") as file:
        while video is None:
            file.seek(offset)
            part, before = file.read(CHUNK), offset
            try:
                if not part:
                    raise ConnectionError("all parts are sent, but there is no answer yet")
                code, headers, content = send("PUT", address, part, {
                    "Content-Range": f"bytes {offset}-{offset + len(part) - 1}/{size}",
                    "Content-Type": "application/octet-stream"})
                if code == 308:
                    offset = received_bytes(headers)
                else:
                    video = json.loads(content)
            except (ApiError, *NETWORK_ERRORS) as error:
                if isinstance(error, ApiError) and error.code < 500:
                    raise
                pause(failures, error)
                offset, video = upload_status(address, size)
            failures = 0 if video or offset > before else failures + 1
            if failures > 5:
                raise UserError("YouTube accepts no more data at the moment. Run the same command again later.")
            if video is None:
                print(f"  {offset / size:.0%}", flush=True)
    return video
