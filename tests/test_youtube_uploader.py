"""Tests for the youtube-uploader skill, against a small local copy of the YouTube API.

Nothing leaves the computer, and ffprobe isn't needed. Run: python3 -m unittest -v
"""

from __future__ import annotations

import contextlib
import email
import hashlib
import base64
import http.server
import io
import json
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from email.policy import HTTP
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = REPO_ROOT / "youtube-uploader"
sys.path.insert(0, str(SKILL_DIR / "scripts"))

import google_client as google  # noqa: E402
import video_files as files  # noqa: E402
import youtube_upload as tool  # noqa: E402

KEPT_IF_OMITTED = ("uploadStatus", "privacyStatus", "selfDeclaredMadeForKids", "containsSyntheticMedia")


def png(width: int = 1280, height: int = 720, extra: bytes = b"") -> bytes:
    return b"\x89PNG\r\n\x1a\n" + bytes(8) + struct.pack(">II", width, height) + extra


def text(title: str = "A title", description: str = "Some text", tags: str = "AI, two words") -> str:
    return f"**Title:** {title}\n\n**Description:**\n\n{description}\n\n**Tags:** {tags}\n"


class FakeYouTube(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self):
        super().__init__(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server_port}"
        self.videos, self.captions, self.thumbnails, self.sessions = {}, [], {}, {}
        self.playlists, self.items, self.others = {}, [], []
        self.token, self.renewals = "t0", 0
        self.long_videos, self.channel = "allowed", "UC1"
        self.faults = []        # (pattern of the request, part of Content-Range or None, code or "drop", reason)
        self.log, self.redirect = [], None

    def writes(self) -> list[str]:
        return [name for name, _, _ in self.log if not name.startswith("GET") and "/token" not in name]

    def count(self, pattern: str) -> int:
        return sum(bool(re.search(pattern, name)) for name, _, _ in self.log)


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def reply(self, code: int, data: dict | None = None, headers: dict | None = None) -> None:
        body = json.dumps(data or {}).encode()
        self.send_response(code)
        for key, value in {**(headers or {}), "Content-Length": len(body)}.items():
            self.send_header(key, str(value))
        self.end_headers()
        self.wfile.write(body)

    def fail(self, code: int, reason: str) -> None:
        self.reply(code, {"error": {"code": code, "message": reason, "errors": [{"reason": reason}]}},
                   {"Retry-After": "7"} if code == 503 else None)

    def answer(self):
        server, parts = self.server, urllib.parse.urlsplit(self.path)
        query = dict(urllib.parse.parse_qsl(parts.query))
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        name = f"{self.command} {parts.path}"
        server.log.append((name, query, body))
        for fault in server.faults:
            if re.search(fault[0], name) and (fault[1] is None or fault[1] in str(self.headers.get("Content-Range"))):
                server.faults.remove(fault)
                if fault[2] == "drop":      # keep half of the part, then cut the connection
                    server.sessions[parts.path]["data"] += body[:len(body) // 2]
                    self.close_connection = True
                    return self.connection.close()
                return self.fail(fault[2], fault[3])
        if parts.path == "/revoke":
            return self.reply(200)
        if parts.path == "/token":
            if dict(urllib.parse.parse_qsl(body.decode())).get("refresh_token") == "dead":
                return self.reply(400, {"error": "invalid_grant"})
            server.renewals += 1
            server.token = f"t{server.renewals}"
            return self.reply(200, {"access_token": server.token, "expires_in": 3600})
        if self.headers["Authorization"] != f"Bearer {server.token}":
            return self.fail(401, "authError")
        if server.redirect:
            return self.reply(302, None, {"Location": server.redirect})
        if parts.path.startswith("/session/"):
            return self.upload_part(parts.path, body)
        method = "_".join(["on", self.command.lower(), *re.sub(r"^(/upload)?/youtube/v3/", "", parts.path).split("/")])
        if parts.path == "/upload/youtube/v3/videos":
            method = "on_start_upload"
        getattr(self, method)(query, body)

    do_GET = do_POST = do_PUT = answer

    def on_start_upload(self, query, body):
        path = f"/session/{len(self.server.sessions)}"
        self.server.sessions[path] = {"details": json.loads(body), "query": query, "data": b"",
                                      "size": int(self.headers["X-Upload-Content-Length"])}
        self.reply(200, None, {"Location": self.server.url + path})

    def upload_part(self, path, body):
        session = self.server.sessions[path]
        first, last, size = re.fullmatch(r"bytes (?:(\d+)-(\d+)|\*)/(\d+)", self.headers["Content-Range"]).groups()
        if first:
            whole_chunk = len(body) % google.CHUNK == 0 or int(last) + 1 == session["size"]
            if int(first) != len(session["data"]) or int(last) - int(first) + 1 != len(body) or not whole_chunk:
                return self.fail(400, "badRange")
            session["data"] += body
        if len(session["data"]) < session["size"]:
            received = {"Range": f"bytes=0-{len(session['data']) - 1}"} if session["data"] else None
            return self.reply(308, None, received)
        if "id" not in session:
            session["id"] = f"vid{len(self.server.videos):08d}"
            self.server.videos[session["id"]] = {
                "id": session["id"], "data": session["data"], "snippet": session["details"]["snippet"],
                "status": {**session["details"]["status"], "uploadStatus": "processed"},
                "contentDetails": {"duration": "PT1M40S", "hasCustomThumbnail": False}}
        self.reply(201, {"id": session["id"]})

    def on_post_captions(self, query, body):
        message = email.message_from_bytes(
            b"Content-Type: " + self.headers["Content-Type"].encode() + b"\r\n\r\n" + body, policy=HTTP)
        details, content = (part.get_payload(decode=True) for part in message.iter_parts())
        self.server.captions.append({"data": content, "snippet": {
            **json.loads(details)["snippet"], "trackKind": "standard", "status": "serving"}})
        self.reply(200)

    def on_get_captions(self, query, body):
        automatic = {"videoId": query["videoId"], "language": "en", "trackKind": "ASR"}
        tracks = [track["snippet"] for track in self.server.captions if track["snippet"]["videoId"] == query["videoId"]]
        self.reply(200, {"items": [{"snippet": snippet} for snippet in (automatic, *tracks)]})

    def on_post_thumbnails_set(self, query, body):
        self.server.thumbnails[query["videoId"]] = body
        self.server.videos[query["videoId"]]["contentDetails"]["hasCustomThumbnail"] = True
        self.reply(200)

    def on_get_channels(self, query, body):
        self.reply(200, {"items": [{
            "id": self.server.channel, "snippet": {"title": "Test"}, "status": {"longUploadsStatus": self.server.long_videos},
            "contentDetails": {"relatedPlaylists": {"uploads": "UU1"}}}]})

    def on_get_videos(self, query, body):
        ids = query["id"].split(",")
        if len(ids) > 50:
            return self.fail(400, "tooManyIds")
        found = [self.server.videos[key] for key in ids if key in self.server.videos]
        self.reply(200, {"items": [{key: value for key, value in video.items() if key != "data"} for video in found]})

    def on_put_videos(self, query, body):
        details = json.loads(body)
        part = query["part"]
        old, new = self.server.videos[details["id"]][part], details[part]
        if part == "status":    # what the documentation of videos.update says about omitted fields
            new = {**{key: old[key] for key in KEPT_IF_OMITTED if key in old}, "embeddable": False,
                   "publicStatsViewable": False, "license": "youtube", **new}
        self.server.videos[details["id"]][part] = new
        self.reply(200)

    def on_get_playlistItems(self, query, body):
        rows = self.server.items
        if query["playlistId"] == "UU1":
            rows = self.server.others + [{"snippet": {"title": video["snippet"]["title"], "resourceId": {"videoId": key}}}
                                         for key, video in self.server.videos.items()]
            if not rows:
                return self.fail(404, "playlistNotFound")
        else:
            rows = [row for row in rows if row["snippet"]["playlistId"] == query["playlistId"]]
        start = int(query.get("pageToken", 0))      # two per page, to test the paging
        more = {"nextPageToken": str(start + 2)} if start + 2 < len(rows) else {}
        self.reply(200, {"items": rows[start:start + 2], **more})

    def on_post_playlistItems(self, query, body):
        self.server.items.append(json.loads(body))
        self.reply(200)

    def on_get_playlists(self, query, body):
        self.reply(200, {"items": [{"id": key, **value} for key, value in self.server.playlists.items()]})

    def on_post_playlists(self, query, body):
        key = f"PL{len(self.server.playlists)}"
        self.server.playlists[key] = json.loads(body)
        self.reply(200, {"id": key})


class ToolTestCase(unittest.TestCase):
    """A project with three videos of 100 seconds, and a signed-in user."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.youtube = FakeYouTube()
        threading.Thread(target=self.youtube.serve_forever, kwargs={"poll_interval": 0.005}, daemon=True).start()
        self.addCleanup(self.youtube.server_close)
        self.addCleanup(self.youtube.shutdown)
        url = self.youtube.url
        self.patch(google, CONFIG=self.root / "config", API=url, AUTH_URL=url + "/auth", TOKEN_URL=url + "/token",
                   REVOKE_URL=url + "/revoke", CHUNK=1024, FIRST_WAIT=0)
        self.waits = []
        self.patch(google.time, sleep=self.waits.append)
        self.length = 100.0
        self.patch(tool, media_length=lambda path: self.length, require_ffprobe=lambda: None)
        self.patch(files, media_length=lambda path: self.length, require_ffprobe=lambda: None)
        google.save_json(google.CONFIG / "client.json", {"installed": {"client_id": "c", "client_secret": "s"}})
        google.save_json(google.CONFIG / "token.json", {"access": "t0", "until": 9e12, "refresh": "r"})
        self.folder = google.CONFIG / "projects/demo"
        for name in ("1", "2", "3"):
            media = self.root / "my media" / name
            media.mkdir(parents=True)
            (media / "text.md").write_text(text(f"Video {name}", f"Text “{name}”", f"AI, two words {name}"), encoding="utf-8")
            (media / "a.mp4").write_bytes(name.encode() * 5000)
            (media / "a.srt").write_text(f"1\n00:00:01,000 --> 00:01:39,000\n“{name}”\n", encoding="utf-8")
            (media / "t.png").write_bytes(png(extra=name.encode()))
        self.project = {"category": "27", "language": "en", "made_for_kids": False, "realistic_ai_content": False,
                        "paid_promotion": False, "videos": {name: self.entry(name) for name in ("1", "2", "3")}}
        self.save_project()

    def patch(self, target, **values):
        patcher = mock.patch.multiple(target, **values)
        patcher.start()
        self.addCleanup(patcher.stop)

    def entry(self, name):
        media = self.root / "my media" / name
        return {"text": f"{media}/text.md", "video": f"{media}/a.mp4", "subtitles": f"{media}/a.srt", "thumbnail": f"{media}/t.png"}

    def file(self, name, kind):
        return Path(self.project["videos"][name][kind])

    def save_project(self, **changes):
        self.project.update(changes)
        google.save_json(self.folder / "project.json", self.project)

    def state(self):
        return json.loads((self.folder / "state.json").read_text(encoding="utf-8"))

    def run_tool(self, *args, code=0, says=None):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            result = tool.main(["-p", "demo", *args])
        self.assertEqual(result, code, output.getvalue())
        if says:
            self.assertIn(says, output.getvalue())
        return output.getvalue()

    def video(self, name):
        return self.youtube.videos[self.state()["videos"][name]["id"]]

    def assert_uploaded_once(self, name="1"):
        self.assertEqual([video["data"] for video in self.youtube.videos.values()], [self.file(name, "video").read_bytes()])
        self.assertEqual(len(self.youtube.captions), 1)


class UploadTests(ToolTestCase):
    def test_plan_changes_nothing_and_shows_settings(self):
        output = self.run_tool("upload", "all", says="Add --yes")
        self.assertIn("made for kids: no; realistic AI content: no; paid promotion: no", output)
        self.assertEqual(self.youtube.writes(), [])

    def test_everything_arrives_and_a_second_run_sends_nothing(self):
        self.run_tool("upload", "all", "--yes")
        for name in ("1", "2", "3"):
            video = self.video(name)
            self.assertEqual(video["data"], self.file(name, "video").read_bytes())
            self.assertEqual(video["snippet"], {
                "title": f"Video {name}", "description": f"Text “{name}”", "tags": ["AI", f"two words {name}"],
                "categoryId": "27", "defaultLanguage": "en", "defaultAudioLanguage": "en"})
            self.assertEqual(video["status"]["privacyStatus"], "private")
            tracks = [track for track in self.youtube.captions if track["snippet"]["videoId"] == video["id"]]
            self.assertEqual([track["data"] for track in tracks], [self.file(name, "subtitles").read_bytes()])
            self.assertEqual(self.youtube.thumbnails[video["id"]], self.file(name, "thumbnail").read_bytes())
        self.assertEqual({session["query"]["notifySubscribers"] for session in self.youtube.sessions.values()}, {"false"})
        self.run_tool("verify", "all")
        before = self.youtube.writes()
        self.run_tool("upload", "all", "--yes", says="to do: nothing")
        self.assertEqual(self.youtube.writes(), before)

    def test_declarations_of_project_and_video(self):
        self.project["videos"]["2"]["paid_promotion"] = False
        self.save_project(made_for_kids=True, realistic_ai_content=True, paid_promotion=True, category="28")
        self.run_tool("upload", "1", "2", "--yes")
        first, second = (session["details"] for session in self.youtube.sessions.values())
        self.assertTrue(first["status"]["selfDeclaredMadeForKids"] and first["status"]["containsSyntheticMedia"])
        self.assertEqual(first["snippet"]["categoryId"], "28")
        self.assertTrue(first["paidProductPlacementDetails"]["hasPaidProductPlacement"])
        self.assertFalse(second["paidProductPlacementDetails"]["hasPaidProductPlacement"])

    def test_subtitles_and_thumbnail_are_optional(self):
        self.save_project(videos={"solo": {key: self.entry("1")[key] for key in ("text", "video")}})
        self.run_tool("upload", "solo", "--yes")
        self.assertEqual((len(self.youtube.videos), self.youtube.captions, self.youtube.thumbnails), (1, [], {}))
        self.run_tool("verify", "all")

    def test_one_fault_gives_one_correct_video(self):
        for part, code in (("2048-", "drop"), ("4096-", "drop"), ("1024-", 503), ("1024-", 401), ("0-", 500)):
            with self.subTest(part=part, code=code):
                self.youtube.videos.clear()
                self.youtube.captions.clear()
                (self.folder / "state.json").unlink(missing_ok=True)
                self.youtube.faults.append(("PUT /session", f"bytes {part}", code, "fault"))
                self.run_tool("upload", "1", "--yes")
                self.assertEqual(self.youtube.faults, [])
                self.assert_uploaded_once()

    def test_dropped_part_and_failed_status_question(self):
        self.youtube.faults += [("PUT /session", "bytes 1024-", "drop", ""), ("PUT /session", "bytes */", 503, "x")]
        self.run_tool("upload", "1", "--yes")
        self.assert_uploaded_once()
        self.assertEqual(self.youtube.count("badRange"), 0)
        self.assertIn(7, self.waits, "Retry-After is used")

    def test_stopped_upload_continues_in_the_same_session(self):
        self.youtube.faults.append(("PUT /session", "bytes 2048-", 403, "quotaExceeded"))
        self.run_tool("upload", "1", "--yes", code=1, says="quotaExceeded")
        self.run_tool("upload", "1", "--yes")
        self.assertEqual(len(self.youtube.sessions), 1)
        self.assert_uploaded_once()

    def stop_before_the_id_is_saved(self):
        save = tool.Progress.save

        def broken(progress):
            if progress.videos["1"].get("id"):
                raise KeyboardInterrupt
            save(progress)
        with mock.patch.object(tool.Progress, "save", broken):
            self.run_tool("upload", "1", "--yes", code=1, says="Stopped.")

    def test_complete_upload_without_a_saved_id(self):
        self.stop_before_the_id_is_saved()
        self.run_tool("upload", "1", "--yes")
        self.assert_uploaded_once()

    def test_file_changed_after_a_complete_upload(self):
        self.stop_before_the_id_is_saved()
        self.file("1", "video").write_bytes(b"new" * 3000)
        self.run_tool("upload", "1", "--yes", code=1, says="YouTube has the earlier version")
        self.run_tool("upload", "1", "--yes", code=1, says="YouTube has the earlier version")
        self.assertEqual((len(self.youtube.videos), self.youtube.captions), (1, []))

    def test_details_changed_after_a_partial_upload(self):
        self.youtube.faults.append(("PUT /session", "bytes 2048-", 403, "quotaExceeded"))
        self.run_tool("upload", "1", "--yes", code=1)
        self.save_project(realistic_ai_content=True)
        self.run_tool("upload", "1", "--yes")
        self.assert_uploaded_once()
        self.assertTrue(self.video("1")["status"]["containsSyntheticMedia"])
        self.run_tool("verify", "1")

    def test_details_changed_after_a_complete_upload(self):
        self.stop_before_the_id_is_saved()
        self.save_project(paid_promotion=True)
        self.run_tool("upload", "1", "--yes", says="paid promotion setting was sent as 'no'")
        self.run_tool("publish", "1", "--to", "public", "--yes", code=1, says="paid promotion")
        self.run_tool("replaced", "1", says="Add --yes")
        self.run_tool("verify", "1", code=1)
        self.run_tool("replaced", "1", "--yes")
        self.run_tool("verify", "1")

    def test_same_file_under_another_name(self):
        self.run_tool("upload", "1", "--yes")
        self.save_project(videos={"new": {"text": self.entry("2")["text"], "video": self.entry("1")["video"]}})
        self.run_tool("upload", "new", "--yes", code=1, says="already uploaded as '1'")
        self.assertEqual(len(self.youtube.videos), 1)

    def test_file_changed_after_a_partial_upload(self):
        self.youtube.faults.append(("PUT /session", "bytes 2048-", 403, "quotaExceeded"))
        self.run_tool("upload", "1", "--yes", code=1)
        self.file("1", "video").write_bytes(b"new" * 3000)
        self.run_tool("upload", "1", "--yes")
        self.assert_uploaded_once()

    def test_expired_session_does_not_start_again(self):
        self.youtube.faults.append(("PUT /session", "bytes 2048-", 403, "quotaExceeded"))
        self.run_tool("upload", "1", "--yes", code=1)
        self.youtube.faults.append(("PUT /session", None, 404, "notFound"))
        self.run_tool("upload", "1", "--yes", code=1, says="has expired")
        self.assertEqual(len(self.youtube.sessions), 1)

    def test_server_that_accepts_nothing(self):
        self.youtube.faults += [("PUT /session", "bytes 0-", 500, "x")] * 10
        self.run_tool("upload", "1", "--yes", code=1, says="accepts no more data")

    def test_failed_subtitles_are_not_repeated_blindly(self):
        self.youtube.faults.append(("POST /upload/youtube/v3/captions", None, 503, "backendError"))
        self.run_tool("upload", "1", "--yes", code=1)
        self.assertEqual(self.youtube.count("POST /upload/youtube/v3/captions"), 1)
        self.run_tool("upload", "1", "--yes")
        self.assert_uploaded_once()
        self.assertEqual(len(self.youtube.thumbnails), 1)

    def test_subtitles_that_arrived_without_an_answer(self):
        self.run_tool("upload", "1", "--yes")
        state = self.state()
        del state["videos"]["1"]["captions"]
        google.save_json(self.folder / "state.json", state)
        self.run_tool("upload", "1", "--yes")
        self.assertEqual(len(self.youtube.captions), 1)

    def test_title_already_on_the_channel(self):
        self.youtube.others = [{"snippet": {"title": title, "resourceId": {"videoId": "old"}}} for title in ("a", "b", "Video 3")]
        self.run_tool("upload", "3", "--yes", code=1, says="already has a video with this title")
        self.assertEqual(self.youtube.writes(), [])

    def test_same_title_twice_in_the_project(self):
        self.file("2", "text").write_text(text("Video 1"), encoding="utf-8")
        self.run_tool("upload", "1", "--yes", code=1, says="videos 1, 2 have the same title")
        self.assertEqual(self.youtube.writes(), [])

    def test_one_bad_file_stops_all(self):
        self.file("2", "thumbnail").write_bytes(b"GIF89a")
        self.run_tool("upload", "all", "--yes", code=1, says="Nothing uploaded")
        self.assertEqual(self.youtube.log, [])

    def test_long_videos_need_permission(self):
        self.length = 1000.0
        for status, message in (("eligible", "Verify a phone number"), ("disallowed", "doesn't allow")):
            self.youtube.long_videos = status
            self.run_tool("upload", "1", "--yes", code=1, says=message)
        self.assertEqual(self.youtube.writes(), [])
        self.length = 100.0
        self.run_tool("upload", "1", "--yes")

    def test_other_channel(self):
        self.run_tool("upload", "1", "--yes")
        self.youtube.channel = "UC2"
        self.run_tool("upload", "2", "--yes", code=1, says="another channel")

    def test_only_one_change_at_a_time(self):
        with google.only_one():
            self.run_tool("upload", "1", "--yes", code=1, says="Another command")
        self.assertEqual(self.youtube.log, [])

    def test_damaged_state_is_kept(self):
        self.run_tool("upload", "1", "--yes")
        for content in ("{", '{"videos": []}', '{"videos": {"1": 5}}'):
            (self.folder / "state.json").write_text(content, encoding="utf-8")
            self.run_tool("upload", "1", "--yes", code=1, says="Don't delete this file")
        self.assertEqual(len(self.youtube.videos), 1)


class AfterUploadTests(ToolTestCase):
    def setUp(self):
        super().setUp()
        self.run_tool("upload", "1", "2", "--yes")

    def test_verify_names_each_difference(self):
        video = self.video("1")
        cases = [("snippet", "title", "x", "title differs"), ("snippet", "tags", ["x"], "tags differs"),
                 ("status", "selfDeclaredMadeForKids", True, "made-for-kids"),
                 ("status", "uploadStatus", "uploaded", "not processed yet"),
                 ("contentDetails", "duration", "PT1H1M40S", "length differs"),
                 ("contentDetails", "hasCustomThumbnail", False, "no custom thumbnail")]
        for part, key, value, message in cases:
            with self.subTest(key=key), mock.patch.dict(video[part], {key: value}):
                self.run_tool("verify", "1", code=1, says=message)
        with mock.patch.dict(self.youtube.captions[0]["snippet"], status="syncing"):
            self.run_tool("verify", "1", code=1, says="subtitles are syncing")
        with mock.patch.object(self.youtube, "captions", []):
            self.run_tool("verify", "1", code=1, says="0 subtitle tracks")
        self.run_tool("verify", "1", says="OK")

    def test_verify_notices_changed_files(self):
        self.file("1", "subtitles").write_text("changed", encoding="utf-8")
        self.file("1", "thumbnail").write_bytes(png(extra=b"changed"))
        output = self.run_tool("verify", "1", code=1, says="subtitles file has changed")
        self.assertIn("thumbnail file has changed", output)
        self.run_tool("publish", "1", "--to", "public", "--yes", code=1)
        self.run_tool("replaced", "1", "--yes")
        self.run_tool("verify", "1")
        state = self.state()                        # saved by a version without hashes
        state["videos"]["1"].update(captions=True, thumbnail=True)
        google.save_json(self.folder / "state.json", state)
        self.run_tool("verify", "1")

    def test_replaced_video_file_is_not_published(self):
        self.file("1", "video").write_bytes(b"new" * 3000)
        self.run_tool("verify", "1", code=1, says="video file has changed")
        self.run_tool("replaced", "1", "--yes")
        self.run_tool("publish", "1", "--to", "public", "--yes", code=1, says="video file has changed")
        self.run_tool("upload", "1", "--yes", code=1, says="earlier version")
        self.assertEqual(self.video("1")["status"]["privacyStatus"], "private")

    def test_missing_file_after_the_upload(self):
        self.file("1", "thumbnail").unlink()
        self.assertIn("2: private", self.run_tool("verify", "1", "2", code=1, says="No such file"))
        self.run_tool("publish", "1", "--to", "public", "--yes", code=1, says="Problem with a file")

    def test_publish_only_with_yes_and_keeps_settings(self):
        status = self.video("1")["status"]
        status.update(containsSyntheticMedia=True, embeddable=False, license="creativeCommon", publicStatsViewable=False)
        self.run_tool("publish", "1", "--to", "public", says="private -> public")
        self.assertEqual(self.video("1")["status"], status)
        self.run_tool("publish", "1", "--to", "public", "--yes")
        self.assertEqual(self.video("1")["status"], {**status, "privacyStatus": "public"})
        self.assertEqual(self.video("2")["status"]["privacyStatus"], "private")

    def test_publish_names_a_removed_schedule(self):
        self.video("1")["status"]["publishAt"] = "2030-01-01T00:00:00Z"
        self.run_tool("publish", "1", "--to", "private", "--yes", says="2030-01-01T00:00:00Z is removed")
        self.assertNotIn("publishAt", self.video("1")["status"])

    def test_publish_refuses_all_if_one_is_not_ready(self):
        self.video("2")["status"]["uploadStatus"] = "uploaded"
        self.run_tool("publish", "all", "--to", "public", "--yes", code=1, says="Not uploaded yet: 3")
        self.run_tool("publish", "1", "2", "--to", "unlisted", "--yes", code=1, says="Nothing changed")
        self.assertEqual(self.video("1")["status"]["privacyStatus"], "private")
        self.run_tool("publish", "1", "2", "--to", "private", "--yes")

    def test_missing_subtitles_are_not_published(self):
        self.youtube.faults.append(("POST /upload/youtube/v3/captions", None, 403, "quotaExceeded"))
        self.run_tool("upload", "3", "--yes", code=1)
        self.run_tool("publish", "3", "--to", "public", "--yes", code=1, says="subtitles not sent yet")

    def test_text_shows_the_change_and_needs_yes(self):
        self.file("1", "text").write_text(text("Better", "New text"), encoding="utf-8")
        output = self.run_tool("text", "1", says="title -Video 1")
        self.assertIn("title +Better", output)
        self.assertEqual(self.video("1")["snippet"]["title"], "Video 1")
        self.run_tool("text", "1", "--yes")
        self.assertEqual(self.video("1")["snippet"]["title"], "Better")
        self.run_tool("verify", "1")

    def test_text_is_checked_before_anything_is_sent(self):
        self.file("1", "text").write_text(text("Better"), encoding="utf-8")
        self.file("2", "text").write_text(text("x" * 101), encoding="utf-8")
        self.run_tool("text", "1", "2", "--yes", code=1, says="101 characters")
        self.assertEqual(self.video("1")["snippet"]["title"], "Video 1")

    def test_video_deleted_in_studio(self):
        identifier = self.state()["videos"]["1"]["id"]
        self.run_tool("forget", "1", "--yes", code=1, says="still on the channel")
        del self.youtube.videos[identifier]
        self.run_tool("verify", "1", code=1, says="not on the channel")
        self.run_tool("publish", "1", "--to", "public", "--yes", code=1, says="No longer on the channel")
        self.run_tool("forget", "1", says="Add --yes")
        self.assertIn("1", self.state()["videos"])
        self.run_tool("forget", "1", "--yes")
        self.assertNotIn("1", self.state()["videos"])

    def test_forget_keeps_an_upload_that_can_continue(self):
        self.youtube.faults.append(("PUT /session", "bytes 2048-", 403, "quotaExceeded"))
        self.run_tool("upload", "3", "--yes", code=1)
        self.run_tool("forget", "3", "--yes", code=1, says="can still continue")
        self.youtube.faults.append(("PUT /session", None, 403, "forbidden"))
        self.run_tool("forget", "3", "--yes", code=1, says="forbidden")
        self.assertIn("3", self.state()["videos"])
        self.youtube.others = [{"snippet": {"title": "Video 3", "resourceId": {"videoId": "copy"}}}]
        self.file("3", "text").write_text(text("Renamed"), encoding="utf-8")
        self.run_tool("forget", "3", "--yes", code=1, says="still on the channel")
        self.youtube.others = []
        self.youtube.faults.append(("PUT /session", None, 410, "gone"))
        self.run_tool("forget", "3", "--yes")

    def test_playlist(self):
        self.run_tool("playlist", "2", "1", "--title", "Course", "--to", "unlisted", says="Add --yes")
        self.assertEqual(self.youtube.playlists, {})
        for _ in range(2):
            self.run_tool("playlist", "2", "1", "--title", "Course", "--to", "unlisted", "--yes")
        order = [item["snippet"]["resourceId"]["videoId"] for item in self.youtube.items]
        self.assertEqual(order, [self.video("2")["id"], self.video("1")["id"]])
        self.run_tool("playlist", "1", "--title", "Other", "--to", "public", "--yes", says="New playlist")
        self.assertEqual(len(self.youtube.playlists), 2)
        self.run_tool("playlist", "1", "--title", "Course", "--to", "public", "--yes", code=1, says="exists and is unlisted")

    def test_playlist_errors(self):
        for request in ("playlists", "playlistItems"):
            self.youtube.log.clear()
            self.youtube.faults.append((f"POST /youtube/v3/{request}$", None, 503, "x"))
            self.run_tool("playlist", "1", "--title", "C", "--to", "public", "--yes", code=1)
            self.assertEqual(self.youtube.count(f"POST /youtube/v3/{request}$"), 1, "a second try could add it twice")
        self.youtube.playlists.clear()          # deleted in YouTube Studio
        self.run_tool("playlist", "1", "--title", "C", "--to", "public", "--yes", says="New playlist")

    def test_every_change_uses_the_lock(self):
        with google.only_one():
            for command in (["publish", "1", "--to", "public"], ["text", "1"], ["forget", "1"], ["replaced", "1"],
                            ["playlist", "--title", "C", "--to", "public"]):
                self.run_tool(*command, "--yes", code=1, says="Another command")

    def test_links(self):
        self.assertEqual(self.run_tool("links").splitlines(),
                         [f"{name}\thttps://youtu.be/{self.video(name)['id']}" for name in ("1", "2")])

    def test_more_than_fifty_videos(self):
        self.assertEqual(len(tool.fetch([self.video("1")["id"], *["none"] * 60, self.video("2")["id"]], "status")), 2)


class SignInTests(ToolTestCase):
    def test_expired_access_is_renewed(self):
        google.save_json(google.CONFIG / "token.json", {"access": "old", "until": 0, "refresh": "r"})
        self.youtube.faults.append(("POST /token", None, 503, "x"))
        self.run_tool("channel", says="Test (UC1)")
        saved = json.loads((google.CONFIG / "token.json").read_text(encoding="utf-8"))
        self.assertEqual((saved["access"], saved["refresh"]), ("t1", "r"))
        self.assertGreater(saved["until"], time.time())

    def test_withdrawn_sign_in(self):
        google.save_json(google.CONFIG / "token.json", {"access": "old", "until": 0, "refresh": "dead"})
        self.run_tool("channel", code=1, says="Run: login")
        google.save_json(google.CONFIG / "token.json", {})
        self.run_tool("channel", code=1, says="damaged")

    def test_missing_key_and_sign_in(self):
        (google.CONFIG / "token.json").unlink()
        self.run_tool("channel", code=1, says="Not signed in")
        (google.CONFIG / "client.json").write_text('{"web": {}}', encoding="utf-8")
        self.run_tool("channel", code=1, says="Desktop app")
        (google.CONFIG / "client.json").unlink()
        self.run_tool("channel", code=1, says="No Google key")

    def test_login(self):
        seen = {}

        def browser(url):
            seen.update(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
            unused = socket.create_connection(("127.0.0.1", urllib.parse.urlsplit(seen["redirect_uri"]).port))

            def approve():
                with contextlib.suppress(urllib.error.HTTPError):
                    urllib.request.urlopen(f"{seen['redirect_uri']}/?code=bad&state=wrong")
                urllib.request.urlopen(f"{seen['redirect_uri']}/?code=good&state={seen['state']}").close()
            thread = threading.Thread(target=approve)
            thread.start()
            unused.close()
            self.addCleanup(thread.join)
        with mock.patch.object(google.webbrowser, "open", browser):
            self.run_tool("login", says="Test (UC1)")
        form = dict(urllib.parse.parse_qsl(next(body for name, _, body in self.youtube.log if name == "POST /token").decode()))
        challenge = base64.urlsafe_b64encode(hashlib.sha256(form["code_verifier"].encode()).digest()).rstrip(b"=").decode()
        self.assertEqual((form["code"], seen["code_challenge"], seen["code_challenge_method"]), ("good", challenge, "S256"))
        self.assertEqual((google.CONFIG / "token.json").stat().st_mode & 0o777, 0o600)

    def test_logout(self):
        self.youtube.faults.append(("POST /revoke", None, 500, "x"))
        self.run_tool("logout", code=1, says="didn't withdraw")
        self.assertTrue((google.CONFIG / "token.json").exists())
        self.youtube.log.clear()
        self.run_tool("logout", says="Signed out.")
        self.assertEqual(self.youtube.count("POST /revoke"), 1)
        self.assertFalse((google.CONFIG / "token.json").exists())

    def test_secrets_go_only_to_google(self):
        other = FakeYouTube()
        self.addCleanup(other.server_close)
        self.youtube.redirect = other.url
        self.run_tool("channel", code=1)
        for url in ("https://example.com/x", "http://www.googleapis.com/x", "https://evilgoogleapis.com/x"):
            with self.assertRaises(files.UserError):
                google.send("GET", url)

    def test_reading_is_repeated_after_server_errors(self):
        self.youtube.faults += [("GET /youtube/v3/channels", None, 500, "x")] * 4
        self.run_tool("channel")
        self.youtube.faults += [("GET /youtube/v3/channels", None, 500, "x")] * 5
        self.run_tool("channel", code=1, says="HTTP 500")
        with mock.patch.object(google, "send", side_effect=[ConnectionError("x"), (200, {}, b"{}")]):
            self.assertEqual(google.call("GET", "/x", {}), {})

    def test_old_timeout_class_is_repeated(self):
        self.assertTrue(issubclass(socket.timeout, google.NETWORK_ERRORS))


class ProjectTests(ToolTestCase):
    def test_example_files_work_after_the_declarations_are_set(self):
        example = json.loads((SKILL_DIR / "assets/project.example.json").read_text(encoding="utf-8"))
        google.save_json(self.folder / "project.json", example)
        self.assertEqual(self.run_tool("check", "all", code=1).count("must be true or false"), 3)
        title, description, tags = files.parse_text(SKILL_DIR / "assets/video.example.md")
        self.assertEqual((title, len(tags)), ("At most 100 characters", 3))
        self.assertEqual(files.chapter_warnings(description, 4000), [])

    def test_wrong_project_files(self):
        entry = self.entry("1")
        cases = [({"category": 27}, "'category' must be text in quotes"), ({"extra": 1}, "unknown field 'extra'"),
                 ({"videos": {}}, "at least one video"), ({"videos": {"all": entry}}, "not 'all'"),
                 ({"videos": {"1": {**entry, "subtitle": "x"}}}, "unknown field 'subtitle'"),
                 ({"videos": {"1": {"text": "x"}}}, "'video' is missing"),
                 ({"videos": {"1": {**entry, "made_for_kids": "no"}}}, "must be true or false")]
        original = dict(self.project)
        for change, message in cases:
            with self.subTest(message=message):
                google.save_json(self.folder / "project.json", {**original, **change})
                self.run_tool("check", "all", code=1, says=message)
        (self.folder / "project.json").write_text('{"category": "27",}', encoding="utf-8")
        self.run_tool("check", "all", code=1, says="not valid JSON")

    def test_paths_are_relative_to_the_project(self):
        for kind in ("text", "video"):
            shutil.copy(self.file("1", kind), self.folder / kind)
        self.save_project(videos={"1": {"text": "text", "video": "video"}})
        self.run_tool("check", "all")

    def test_check_reports_every_video(self):
        self.file("1", "text").unlink()
        self.file("2", "text").write_bytes("**Title:** ü".encode("latin-1"))
        output = self.run_tool("check", "all", code=1)
        self.assertIn("File not found", output)
        self.assertIn("not UTF-8", output)
        self.assertIn("3: OK", output)

    def test_wrong_usage(self):
        for args in (["upload"], ["upload", "9"], ["publish", "1"], ["playlist", "--to", "public"], ["--ye", "upload", "1"]):
            with self.subTest(args=args), self.assertRaises(SystemExit) as stop:
                self.run_tool(*args)
            self.assertEqual(stop.exception.code, 2)

    def test_projects(self):
        self.assertEqual(self.run_tool("projects"), "demo\n")
        (self.folder / "project.json").unlink()
        self.run_tool("projects", says="No projects yet")


class TextFileTests(unittest.TestCase):
    def parse(self, content: bytes | str):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "text.md"
            path.write_bytes(content if isinstance(content, bytes) else content.encode())
            return files.parse_text(path)

    def test_accepted_forms(self):
        expected = ("A title", "Some text", ["AI", "two words"])
        plain = text()
        for form in (plain, "# Heading\n\n" + plain, plain.replace("\n", "\r\n"), b"\xef\xbb\xbf" + plain.encode(),
                     plain.replace("**Description:**\n\n", "**Description:** ")):
            self.assertEqual(self.parse(form), expected)
        self.assertEqual(self.parse(text(tags=""))[2], [])

    def test_refused_forms(self):
        for form, message in ((text() + "\n## Notes\nprivate\n", "after the \\*\\*Tags"), ("**Title:** x\n", "missing"),
                              (text().replace("A title", "A title\nsecond line"), "one line")):
            with self.assertRaisesRegex(files.UserError, message):
                self.parse(form)


class CheckTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        patcher = mock.patch.object(files, "media_length", lambda path: 100.0)
        patcher.start()
        self.addCleanup(patcher.stop)

    def check(self, srt="00:00:01,000 --> 00:01:30,000", image=png(), **changes):
        for name, content in (("a.mp4", b"x"), ("a.srt", srt.encode()), ("t.png", image)):
            (self.root / name).write_bytes(content)
        values = dict(name="1", title="T", description="D", tags=["AI"], video=self.root / "a.mp4",
                      subtitles=self.root / "a.srt", thumbnail=self.root / "t.png", category="27", language="en",
                      made_for_kids=False, realistic_ai_content=False, paid_promotion=False)
        errors, warnings = files.check_video(files.Video(**{**values, **changes}))
        return "; ".join(errors), "; ".join(warnings)

    def test_good_video(self):
        self.assertEqual(self.check(title="T" * 100, description="D" * 5000), ("", ""))
        self.assertEqual(self.check(description="0:00 A\n0:20 B\n1:00 C", image=b"\xff\xd8\xff"), ("", ""))

    def test_errors(self):
        for change, message in ((dict(title=""), "empty"), (dict(title="T" * 101), "101 characters"),
                                (dict(description="D" * 5001), "5001 characters"), (dict(description="a < b"), "< or >"),
                                (dict(tags=["ab cd"] * 63), "tags take 503"), (dict(tags=["R"]), "drops tags"),
                                (dict(tags=["x" * 101]), "drops tags"), (dict(tags=["AI", "ai"]), "listed twice"),
                                (dict(srt="WEBVTT"), "no SRT times"), (dict(srt="00:00:01,000 --> 00:02:00,000"), "end at 120 s"),
                                (dict(image=b"GIF89a"), "not a PNG or JPEG"), (dict(image=png()[:12]), "damaged"),
                                (dict(image=png(1280, 0)), "damaged"), (dict(video=Path("/none.mp4")), "file not found")):
            with self.subTest(message=message):
                self.assertIn(message, self.check(**change)[0])

    def test_warnings_do_not_block(self):
        for change, message in ((dict(description="**bold**"), "Markdown"), (dict(description="0:00 A\n0:05 B\n1:00 C"), "chapters"),
                                (dict(description="10:30 Daily show"), "chapters"), (dict(description="0:00 A\n0:20 B\n1:35 C"), "chapters"),
                                (dict(srt="00:00:01,000 --> 00:00:30,000"), "stop 70 s before"),
                                (dict(image=png(1080, 1920)), "recommends")):
            with self.subTest(message=message):
                errors, warnings = self.check(**change)
                self.assertEqual(errors, "")
                self.assertIn(message, warnings)


class MediaLengthTests(unittest.TestCase):
    def length(self, output: str, code: int = 0) -> float:
        result = subprocess.CompletedProcess([], code, output, "")
        with mock.patch.object(files.subprocess, "run", return_value=result):
            return files.media_length(Path("a.mp4"))

    def test_answers_of_ffprobe(self):
        video = '{"streams": [{"codec_type": "audio"}, {"codec_type": "video"}], "format": {"duration": "12.5"}}'
        self.assertEqual(self.length(video), 12.5)
        for output, code in ((video, 1), (video.replace("video", "data"), 0), ("", 1), (video.replace("12.5", "N/A"), 0)):
            with self.assertRaisesRegex(files.UserError, "not a playable video"):
                self.length(output, code)

    def test_missing_ffprobe(self):
        with mock.patch.object(files.shutil, "which", return_value=None), \
                self.assertRaisesRegex(files.UserError, "Install ffmpeg"):
            files.require_ffprobe()


if __name__ == "__main__":
    unittest.main()
