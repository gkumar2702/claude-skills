#!/usr/bin/env python3
"""Upload videos to YouTube with title, description, tags, subtitles and thumbnail.

  youtube_upload.py login | logout | channel | projects
  youtube_upload.py -p PROJECT check all
  youtube_upload.py -p PROJECT upload 1 2 --yes
  youtube_upload.py -p PROJECT verify all
  youtube_upload.py -p PROJECT publish 1 2 --to public --yes
  youtube_upload.py -p PROJECT text 1 --yes
  youtube_upload.py -p PROJECT playlist [1 2] --title "My course" --to public --yes
  youtube_upload.py -p PROJECT replaced 1 --yes
  youtube_upload.py -p PROJECT links
  youtube_upload.py -p PROJECT forget 1 --yes

A project is ~/.config/youtube-uploader/projects/PROJECT/project.json; see
assets/project.example.json. New videos are always private. Commands that change
something only print their plan without --yes. Every step is saved, so a second
run continues and does not upload a video twice.

Exit code 0 = done, 1 = problems found or stopped, 2 = wrong usage.
"""

from __future__ import annotations

import argparse
import contextlib
import difflib
import hashlib
import json
import re
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import google_client as google  # noqa: E402
from google_client import ApiError, call, pages  # noqa: E402
from video_files import (  # noqa: E402
    Project, UserError, Video, check_project, image_type, load_project, media_length, read_json,
    require_ffprobe, tags_length, text_errors)

PLAN_ONLY = "This was only the plan. Add --yes to do it."
VIDEO_PARTS = "snippet,status,contentDetails,processingDetails"
LONG_VIDEO = 15 * 60
PROJECT_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
# YouTube doesn't return these two, so the values that were sent are saved.
HIDDEN_DECLARATIONS = {"realistic_ai_content": "realistic AI content", "paid_promotion": "paid promotion"}


# ---------- channel and saved progress ----------

def my_channel() -> dict:
    parts = {"part": "snippet,status,contentDetails", "mine": "true"}
    items = call("GET", "/youtube/v3/channels", parts).get("items")
    if not items:
        raise UserError("This Google account has no YouTube channel. Create one in YouTube first.")
    channel = items[0]
    return {"id": channel["id"], "title": channel["snippet"]["title"],
            "long_videos": channel["status"].get("longUploadsStatus", "unknown"),
            "uploads": channel["contentDetails"]["relatedPlaylists"]["uploads"]}


def titles_on_channel(channel: dict) -> dict[str, str]:
    """Title and id of every video, private ones included."""
    try:
        return {item["snippet"]["title"]: item["snippet"]["resourceId"]["videoId"]
                for item in pages("playlistItems", {"part": "snippet", "playlistId": channel["uploads"]})}
    except ApiError as error:
        if error.reason == "playlistNotFound":      # a channel without videos
            return {}
        raise


class Progress:
    """What has been uploaded for one project: id, open session, hashes of the sent files."""

    def __init__(self, project: Project, channel_id: str | None = None):
        self.path = project.folder / "state.json"
        try:
            data = read_json(self.path) if self.path.is_file() else {}
            videos, playlists = data.get("videos", {}), data.get("playlists", {})
            if not isinstance(videos, dict) or not isinstance(playlists, dict) \
                    or not all(isinstance(saved, dict) for saved in videos.values()):
                raise UserError(f"{self.path} is damaged.")
        except UserError as error:
            raise UserError(f"{error}\nDon't delete this file: it holds the ids of the uploaded videos. "
                            "Restore it from a backup or repair it.") from None
        self.channel, self.videos, self.playlists = data.get("channel", channel_id), videos, playlists
        if channel_id and self.channel != channel_id:
            raise UserError(f"This project was uploaded to another channel ({self.channel}). "
                            "Sign in with that channel.")

    def of(self, name: str) -> dict:
        return self.videos.setdefault(name, {})

    def save(self) -> None:
        google.save_json(self.path, {"channel": self.channel, "videos": self.videos, "playlists": self.playlists})


def file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as file:
        for block in iter(lambda: file.read(2**20), b""):
            digest.update(block)
    return digest.hexdigest()


# ---------- check ----------

def check(project: Project, names: list[str]) -> int:
    results = check_project(project, names)
    for name, (video, errors, warnings) in results.items():
        sizes = (f"title {len(video.title)}/100, description {len(video.description)}/5000, "
                 f"tags {tags_length(video.tags)}/500") if video else "not readable"
        print(f"{name}: {'NOT READY' if errors else 'OK'} ({sizes})")
        for kind, messages in (("error", errors), ("warning", warnings)):
            for message in messages:
                print(f"  {kind}: {message}")
    return int(any(errors for _, errors, _ in results.values()))


# ---------- upload ----------

def snippet(video: Video) -> dict:
    return {"title": video.title, "description": video.description, "tags": video.tags, "categoryId": video.category,
            "defaultLanguage": video.language, "defaultAudioLanguage": video.language}


def upload(project: Project, names: list[str], yes: bool) -> None:
    results = check_project(project, names)
    if any(errors for _, errors, _ in results.values()):
        check(project, names)
        raise UserError("Nothing uploaded. Correct the errors first.")
    videos = [video for video, _, _ in results.values()]
    channel = my_channel()
    progress = Progress(project, channel["id"])
    print(f"Channel: {channel['title']} ({channel['id']})")
    if any(media_length(video.video) > LONG_VIDEO for video in videos):
        if channel["long_videos"] == "eligible":
            raise UserError("The channel can't take videos over 15 minutes yet. "
                            "Verify a phone number at https://www.youtube.com/verify")
        if channel["long_videos"] == "disallowed":
            raise UserError("YouTube doesn't allow videos over 15 minutes on this channel. "
                            "Look for a notice in YouTube Studio.")
    existing = titles_on_channel(channel)
    for video in videos:
        saved = progress.of(video.name)
        if not saved.get("id") and not saved.get("session") and video.title in existing:
            raise UserError(f"{video.name}: the channel already has a video with this title: "
                            f"https://youtu.be/{existing[video.title]}")
        if saved.get("id") and video_file_changed(video, saved):
            raise UserError(old_version(video, saved))
        steps = [step for step, wanted in (("id", True), ("captions", video.subtitles), ("thumbnail", video.thumbnail))
                 if wanted and not saved.get(step)]
        labels = {"id": "video", "captions": "subtitles", "thumbnail": "thumbnail"}
        print(f"{video.name}: {video.title}\n  to do: {', '.join(labels[step] for step in steps) or 'nothing'}")
        if "id" in steps:
            print(f"  settings: private; made for kids: {yes_no(video.made_for_kids)}; realistic AI content: "
                  f"{yes_no(video.realistic_ai_content)}; paid promotion: {yes_no(video.paid_promotion)}; "
                  f"category {video.category}; language {video.language}; embedding allowed; "
                  "standard licence; subscribers are not notified", flush=True)
        if not yes:
            continue
        if "id" in steps:
            upload_video(video, saved, progress, existing)
        if "captions" in steps:
            add_subtitles(video, saved["id"])
            saved["captions"] = file_hash(video.subtitles)
            progress.save()
        if "thumbnail" in steps:
            call("POST", "/upload/youtube/v3/thumbnails/set", {"uploadType": "media", "videoId": saved["id"]},
                 video.thumbnail.read_bytes(), {"Content-Type": image_type(video.thumbnail)})
            saved["thumbnail"] = file_hash(video.thumbnail)
            progress.save()
        for message in declarations_changed(video, saved):
            print(f"  warning: {message}")
        print(f"  finished: https://youtu.be/{saved['id']}", flush=True)
    if not yes:
        print(PLAN_ONLY)


def yes_no(value: bool) -> str:
    return "yes" if value else "no"


def video_file_changed(video: Video, saved: dict) -> bool:
    return bool(saved.get("sha256")) and saved["sha256"] != file_hash(video.video)


def old_version(video: Video, saved: dict) -> str:
    return (f"{video.name}: the video file has changed since the upload, and YouTube has the earlier version: "
            f"https://youtu.be/{saved['id']}. To replace it, delete it in YouTube Studio, "
            f"then run: forget {video.name} --yes")


def declarations_changed(video: Video, saved: dict) -> list[str]:
    sent = saved.get("declarations", {})
    return [f"the {label} setting was sent as '{yes_no(sent[key])}'; correct it in YouTube Studio, "
            f"then run: replaced {video.name} --yes"
            for key, label in HIDDEN_DECLARATIONS.items() if key in sent and sent[key] != getattr(video, key)]


def upload_video(video: Video, saved: dict, progress: Progress, existing: dict[str, str]) -> None:
    size, digest = video.video.stat().st_size, file_hash(video.video)
    for name, other in progress.videos.items():
        if name != video.name and other.get("sha256") == digest:
            place = f"https://youtu.be/{other['id']}" if other.get("id") else "not complete yet"
            raise UserError(f"{video.name}: this video file was already uploaded as {name!r} ({place})")
    details = {"snippet": snippet(video),
               "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": video.made_for_kids,
                          "containsSyntheticMedia": video.realistic_ai_content, "embeddable": True,
                          "license": "youtube", "publicStatsViewable": True},
               "paidProductPlacementDetails": {"hasPaidProductPlacement": video.paid_promotion}}
    details_hash = hashlib.sha256(json.dumps(details, sort_keys=True).encode()).hexdigest()
    offset, new = 0, None
    if saved.get("session"):
        try:
            offset, new = google.upload_status(saved["session"], saved["size"])
        except ApiError as error:
            if error.code in (404, 410):
                raise UserError(f"The interrupted upload of {video.name} has expired. Look in YouTube Studio for a "
                                f"copy and delete it, then run: forget {video.name} --yes") from None
            raise
        # Another file or other details, and the first upload never arrived completely: start again.
        if not new and (saved["sha256"] != digest or saved.get("details") != details_hash):
            del saved["session"]
            offset = 0
    if not saved.get("session"):
        if video.title in existing:
            raise UserError(f"{video.name}: the channel already has a video with this title: "
                            f"https://youtu.be/{existing[video.title]}")
        saved["session"] = google.start_upload({"part": ",".join(details), "notifySubscribers": "false"}, details, size)
        saved.update(sha256=digest, size=size, title=video.title, details=details_hash,
                     declarations={key: getattr(video, key) for key in HIDDEN_DECLARATIONS})
        progress.save()
    new = new or google.send_file(saved["session"], video.video, size, offset)
    saved["id"] = new["id"]
    del saved["session"]
    existing[video.title] = saved["id"]
    progress.save()
    if saved["sha256"] != digest:
        raise UserError(old_version(video, saved))


def subtitle_tracks(video_id: str, language: str) -> list[dict]:
    """Uploaded subtitles, without the automatic ones."""
    tracks = call("GET", "/youtube/v3/captions", {"part": "snippet", "videoId": video_id}).get("items", [])
    return [track["snippet"] for track in tracks
            if track["snippet"]["trackKind"].lower() != "asr" and track["snippet"]["language"] == language]


def add_subtitles(video: Video, video_id: str) -> None:
    if subtitle_tracks(video_id, video.language):
        return                                      # arrived earlier, but the answer was lost
    boundary = "part" + secrets.token_hex(12)
    details = json.dumps({"snippet": {"videoId": video_id, "language": video.language, "name": "", "isDraft": False}})
    body = (f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{details}\r\n"
            f"--{boundary}\r\nContent-Type: application/octet-stream\r\n\r\n").encode()
    body += video.subtitles.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
    call("POST", "/upload/youtube/v3/captions", {"uploadType": "multipart", "part": "snippet"}, body,
         {"Content-Type": f"multipart/related; boundary={boundary}"}, repeat=False)


# ---------- after the upload ----------

def uploaded(project: Project, names: list[str]) -> tuple[Progress, dict[str, dict]]:
    """The saved progress, and what YouTube has for each name."""
    progress = Progress(project, my_channel()["id"])
    missing = [name for name in names if not progress.of(name).get("id")]
    if missing:
        raise UserError(f"Not uploaded yet: {', '.join(missing)}")
    live = fetch([progress.of(name)["id"] for name in names], VIDEO_PARTS)
    return progress, {name: live[progress.of(name)["id"]] for name in names if progress.of(name)["id"] in live}


def fetch(ids: list[str], parts: str) -> dict[str, dict]:
    found = {}
    for start in range(0, len(ids), 50):            # the API takes up to 50 ids
        answer = call("GET", "/youtube/v3/videos", {"part": parts, "id": ",".join(ids[start:start + 50])})
        found.update({item["id"]: item for item in answer.get("items", [])})
    return found


def require_all(names: list[str], live: dict[str, dict]) -> None:
    gone = [name for name in names if name not in live]
    if gone:
        raise UserError(f"No longer on the channel: {', '.join(gone)}. Nothing changed.")


def text_differences(video: Video, live: dict) -> list[str]:
    now, wanted = live["snippet"], snippet(video)
    changed = [key for key, value in wanted.items() if key != "tags" and (now.get(key) or "").strip() != value]
    return changed + (["tags"] if sorted(now.get("tags") or []) != sorted(wanted["tags"]) else [])


def differences(video: Video, saved: dict, live: dict) -> list[str]:
    """What on YouTube is unfinished or differs from the files."""
    status, content = live["status"], live["contentDetails"]
    found = [f"{key} differs" for key in text_differences(video, live)]
    if bool(status.get("selfDeclaredMadeForKids")) != video.made_for_kids:
        found.append("the made-for-kids setting differs")
    if video_file_changed(video, saved):
        found.append("the video file has changed since the upload; YouTube has the earlier version")
    found += declarations_changed(video, saved)
    for label, step, path in (("subtitles", "captions", video.subtitles), ("thumbnail", "thumbnail", video.thumbnail)):
        if path and not saved.get(step):
            found.append(f"{label} not sent yet; run upload again")
        elif path and saved[step] not in (True, file_hash(path)):       # True: sent by an older version
            found.append(f"the {label} file has changed since the upload; replace it in YouTube Studio, "
                         f"then run: replaced {video.name} --yes")
    if video.thumbnail and saved.get("thumbnail") and content.get("hasCustomThumbnail") is False:
        found.append("YouTube shows no custom thumbnail")
    if status["uploadStatus"] != "processed":
        reason = status.get("rejectionReason") or status.get("failureReason") or \
            live.get("processingDetails", {}).get("processingStatus", "")
        state = "not processed yet" if status["uploadStatus"] == "uploaded" else "not usable"
        return [*found, f"{state} ({status['uploadStatus']} {reason})"]
    if abs(video_seconds(content["duration"]) - media_length(video.video)) > 2:
        found.append(f"the length differs ({content['duration']})")
    if video.subtitles and saved.get("captions"):
        tracks = subtitle_tracks(live["id"], video.language)
        if len(tracks) != 1:
            found.append(f"{len(tracks)} subtitle tracks in {video.language}, expected 1")
        elif tracks[0].get("status") != "serving":
            found.append(f"the subtitles are {tracks[0].get('status')}")
    return found


def video_seconds(duration: str) -> int:
    """Seconds of an ISO 8601 duration such as PT1H2M3S."""
    parts = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", duration)
    days, hours, minutes, seconds = (int(part or 0) for part in parts.groups()) if parts else (0, 0, 0, 0)
    return ((days * 24 + hours) * 60 + minutes) * 60 + seconds


def verify(project: Project, names: list[str]) -> int:
    require_ffprobe()
    progress, live = uploaded(project, names)
    problems = 0
    for name in names:
        video_id = progress.of(name)["id"]
        found, visibility = ["not on the channel"], "-"
        if name in live:
            visibility = live[name]["status"]["privacyStatus"]
            try:
                found = differences(project.video(name), progress.of(name), live[name])
            except (UserError, FileNotFoundError, PermissionError) as error:
                found = [str(error)]
        problems += bool(found)
        print(f"{name}: {visibility}, https://youtu.be/{video_id}, {'; '.join(found) or 'OK'}")
    return int(problems > 0)


def publish(project: Project, names: list[str], visibility: str, yes: bool) -> None:
    require_ffprobe()
    progress, live = uploaded(project, names)
    require_all(names, live)
    if visibility != "private":
        problems = [f"{name}: {'; '.join(found)}" for name in names
                    if (found := differences(project.video(name), progress.of(name), live[name]))]
        if problems:
            raise UserError("Nothing changed. Not ready:\n  " + "\n  ".join(problems))
    for name in names:
        status = live[name]["status"]
        scheduled = status.get("publishAt")
        print(f"{name}: {status['privacyStatus']} -> {visibility}"
              + (f"; the scheduled time {scheduled} is removed" if scheduled else ""), flush=True)
        if yes and (scheduled or status["privacyStatus"] != visibility):
            # YouTube resets these three if they are left out, and keeps the declarations.
            kept = {key: status[key] for key in ("embeddable", "license", "publicStatsViewable") if key in status}
            call("PUT", "/youtube/v3/videos", {"part": "status"},
                 {"id": live[name]["id"], "status": {"privacyStatus": visibility, **kept}})
    print("Done." if yes else PLAN_ONLY)


def replace_text(project: Project, names: list[str], yes: bool) -> None:
    videos = {name: project.video(name) for name in names}
    problems = [f"{name}: {'; '.join(errors)}" for name, video in videos.items() if (errors := text_errors(video))]
    if problems:
        raise UserError("Nothing changed. Correct the errors first:\n  " + "\n  ".join(problems))
    _, live = uploaded(project, names)
    require_all(names, live)
    for name, video in videos.items():
        changed = text_differences(video, live[name])
        print(f"{name}: {'replace ' + ', '.join(changed) if changed else 'nothing to change'}")
        for key in changed:
            old, new = live[name]["snippet"].get(key) or "", snippet(video)[key]
            old, new = (", ".join(value) if isinstance(value, list) else value for value in (old, new))
            for line in list(difflib.unified_diff(old.splitlines(), new.splitlines(), lineterm="", n=0))[2:]:
                if not line.startswith("@@"):
                    print(f"  {key} {line}")
        if yes and changed:
            call("PUT", "/youtube/v3/videos", {"part": "snippet"}, {"id": live[name]["id"], "snippet": snippet(video)})
    print("Done." if yes else PLAN_ONLY)


def playlist(project: Project, names: list[str], title: str, visibility: str, yes: bool) -> None:
    progress, live = uploaded(project, names)
    require_all(names, live)
    lists = {item["id"]: item for item in pages("playlists", {"part": "snippet,status", "mine": "true"})}
    same_title = [key for key, item in lists.items() if item["snippet"]["title"] == title]
    playlist_id = progress.playlists.get(title)
    if playlist_id not in same_title:
        playlist_id = same_title[0] if same_title else None
    if playlist_id and lists[playlist_id]["status"]["privacyStatus"] != visibility:
        raise UserError(f"The playlist {title!r} exists and is {lists[playlist_id]['status']['privacyStatus']}, not "
                        f"{visibility}. Change it in YouTube Studio or choose another title.")
    print(f"{'Existing' if playlist_id else 'New'} playlist {title!r} ({visibility}), videos: {', '.join(names)}")
    if not yes:
        print(PLAN_ONLY)
        return
    if not playlist_id:
        details = {"snippet": {"title": title, "defaultLanguage": project.settings["language"]},
                   "status": {"privacyStatus": visibility}}
        playlist_id = call("POST", "/youtube/v3/playlists", {"part": "snippet,status"}, details, repeat=False)["id"]
    progress.playlists[title] = playlist_id
    progress.save()
    present = {item["snippet"]["resourceId"]["videoId"]
               for item in pages("playlistItems", {"part": "snippet", "playlistId": playlist_id})}
    for name in names:
        if live[name]["id"] not in present:
            item = {"playlistId": playlist_id, "resourceId": {"kind": "youtube#video", "videoId": live[name]["id"]}}
            call("POST", "/youtube/v3/playlistItems", {"part": "snippet"}, {"snippet": item}, repeat=False)
    print(f"https://www.youtube.com/playlist?list={playlist_id}")


def replaced(project: Project, names: list[str], yes: bool) -> None:
    """Save that the user has made the changes of these files and settings in YouTube Studio."""
    progress, live = uploaded(project, names)
    require_all(names, live)
    for name in names:
        video, saved = project.video(name), progress.of(name)
        print(f"{name}: save that YouTube has the present subtitles, thumbnail and declarations")
        for step, path in (("captions", video.subtitles), ("thumbnail", video.thumbnail)):
            if path and saved.get(step):
                saved[step] = file_hash(path)
        saved["declarations"] = {key: getattr(video, key) for key in HIDDEN_DECLARATIONS}
    if yes:
        progress.save()
    print("Done." if yes else PLAN_ONLY)


def forget(project: Project, names: list[str], yes: bool) -> None:
    """Remove the progress of videos that are really gone, so that they can be uploaded again."""
    channel = my_channel()
    progress, existing = Progress(project, channel["id"]), titles_on_channel(channel)
    for name in names:
        saved = progress.of(name)
        titles = {project.video(name).title, saved.get("title")}
        if saved.get("id") and fetch([saved["id"]], "id") or titles & set(existing):
            raise UserError(f"{name} is still on the channel. Delete it in YouTube Studio first, to upload it again.")
        if saved.get("session"):
            try:
                google.upload_status(saved["session"], saved["size"])
            except ApiError as error:
                if error.code not in (404, 410):
                    raise
            else:
                raise UserError(f"The upload of {name} can still continue. Run: upload {name} --yes")
        print(f"{name}: remove the saved progress")
        if yes:
            del progress.videos[name]
            progress.save()
    print("Done." if yes else PLAN_ONLY)


def links(project: Project, names: list[str]) -> None:
    progress = Progress(project)
    if not any(progress.of(name).get("id") for name in names):
        print("Nothing uploaded yet.")
    for name in names:
        if progress.of(name).get("id"):
            print(f"{name}\thttps://youtu.be/{progress.of(name)['id']}")


# ---------- command line ----------

def list_projects() -> None:
    folder = google.CONFIG / "projects"
    names = sorted(path.parent.name for path in folder.glob("*/project.json"))
    print("\n".join(names) or f"No projects yet. Copy assets/project.example.json to {folder}/NAME/project.json")


def parse_args(argv: list[str] | None) -> tuple[argparse.ArgumentParser, argparse.Namespace]:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
                                     allow_abbrev=False)
    parser.add_argument("-p", "--project", help="folder name in ~/.config/youtube-uploader/projects")
    parser.add_argument("command", choices=["login", "logout", "channel", "projects", "check", "upload", "verify",
                                            "publish", "text", "playlist", "replaced", "links", "forget"])
    parser.add_argument("videos", nargs="*", help="video names from project.json, or all")
    parser.add_argument("--yes", action="store_true", help="really make the change")
    parser.add_argument("--to", choices=["private", "unlisted", "public"], help="for publish and playlist")
    parser.add_argument("--title", help="for playlist")
    return parser, parser.parse_args(argv)


def run(argv: list[str] | None) -> int:
    parser, args = parse_args(argv)
    if args.command == "projects":
        list_projects()
        return 0
    if args.command == "logout":
        print(google.logout())
        return 0
    if args.command in ("login", "channel"):
        if args.command == "login":
            google.login()
        channel = my_channel()
        print(f"Channel: {channel['title']} ({channel['id']}), videos over 15 minutes: {channel['long_videos']}")
        return 0

    if not args.project or not PROJECT_NAME.fullmatch(args.project):
        parser.error("name the project with -p; 'projects' lists them")
    if args.command in ("publish", "playlist") and not args.to:
        parser.error("add --to private, unlisted or public")
    if args.command == "playlist" and not args.title:
        parser.error("add --title")
    if args.title is not None and not args.title.strip():
        parser.error("the title is empty")
    if not args.videos and args.command not in ("check", "links", "playlist"):
        parser.error("name the videos, or all")
    project = load_project(google.CONFIG / "projects" / args.project)
    names = list(project.entries) if args.videos in ([], ["all"]) else list(dict.fromkeys(args.videos))
    unknown = [name for name in names if name not in project.entries]
    if unknown:
        parser.error(f"not in the project: {', '.join(unknown)}")

    if args.command == "check":
        return check(project, names)
    if args.command == "verify":
        return verify(project, names)
    if args.command == "links":
        links(project, names)
        return 0
    with google.only_one() if args.yes else contextlib.nullcontext():
        if args.command == "upload":
            upload(project, names, args.yes)
        elif args.command == "publish":
            publish(project, names, args.to, args.yes)
        elif args.command == "text":
            replace_text(project, names, args.yes)
        elif args.command == "playlist":
            playlist(project, names, args.title, args.to, args.yes)
        elif args.command == "replaced":
            replaced(project, names, args.yes)
        elif args.command == "forget":
            forget(project, names, args.yes)
    return 0


def main(argv: list[str] | None = None) -> int:
    try:
        return run(argv)
    except UserError as error:
        message = str(error)
    except ApiError as error:
        message = f"YouTube refused the request. {error}\nFinished steps are saved."
    except google.NETWORK_ERRORS as error:
        message = (f"Connection problem: {error or type(error).__name__}\n"
                   "Finished steps are saved; run the same command again.")
    except OSError as error:
        message = f"Problem with a file: {error}"
    except KeyboardInterrupt:
        message = "Stopped. Finished steps are saved; run the same command again to continue."
    print(message, file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
