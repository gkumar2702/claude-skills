"""Project files, video texts, and the offline checks. Nothing here uses the network."""

from __future__ import annotations

import json
import re
import shutil
import struct
import subprocess
from dataclasses import dataclass
from pathlib import Path

DECLARATIONS = ("made_for_kids", "realistic_ai_content", "paid_promotion")
VIDEO_FILES = ("text", "video", "subtitles", "thumbnail")
NAME = re.compile(r"[a-z0-9][a-z0-9-]*")

MAX_TITLE = 100
MAX_DESCRIPTION = 5000
MAX_TAGS = 500
MAX_TAG = 100
MAX_SUBTITLES = 20 * 2**20
MAX_THUMBNAIL = 50 * 2**20


class UserError(Exception):
    """A problem that the user can fix. The message says how."""


@dataclass
class Video:
    name: str
    title: str
    description: str
    tags: list[str]
    video: Path
    subtitles: Path | None
    thumbnail: Path | None
    category: str
    language: str
    made_for_kids: bool
    realistic_ai_content: bool
    paid_promotion: bool


@dataclass
class Project:
    name: str
    folder: Path
    settings: dict
    entries: dict[str, dict]

    def video(self, name: str) -> Video:
        entry = self.entries[name]
        paths = {key: self.folder / Path(entry[key]).expanduser() if entry.get(key) else None
                 for key in VIDEO_FILES}
        title, description, tags = parse_text(paths["text"])
        return Video(name=name, title=title, description=description, tags=tags,
                     video=paths["video"], subtitles=paths["subtitles"], thumbnail=paths["thumbnail"],
                     category=self.settings["category"], language=self.settings["language"],
                     **{key: entry.get(key, self.settings[key]) for key in DECLARATIONS})


# ---------- reading files ----------

def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        raise UserError(f"File not found: {path}") from None
    except UnicodeDecodeError:
        raise UserError(f"{path} is not UTF-8 text. Save it as UTF-8.") from None
    except OSError as error:
        raise UserError(f"Can't read {path}: {error.strerror}") from None


def read_json(path: Path) -> dict:
    try:
        data = json.loads(read_text(path))
    except json.JSONDecodeError as error:
        raise UserError(f"{path} is not valid JSON: {error.msg}, line {error.lineno}") from None
    if not isinstance(data, dict):
        raise UserError(f"{path} must contain a JSON object")
    return data


def load_project(folder: Path) -> Project:
    path = folder / "project.json"
    data = read_json(path)
    problems = [f"unknown field {key!r}" for key in data
                if key not in ("category", "language", "videos", *DECLARATIONS)]
    for key in ("category", "language"):
        if not isinstance(data.get(key), str) or not data[key]:
            problems.append(f"{key!r} must be text in quotes")
    for key in DECLARATIONS:
        if not isinstance(data.get(key), bool):
            problems.append(f"{key!r} must be true or false; the owner of the channel decides")
    entries = data.get("videos")
    if not isinstance(entries, dict) or not entries:
        problems.append("'videos' must list at least one video")
        entries = {}
    for name, entry in entries.items():
        if not NAME.fullmatch(name) or name == "all":
            problems.append(f"video name {name!r}: use small letters, digits and '-', and not 'all'")
        if not isinstance(entry, dict):
            problems.append(f"video {name!r} must be an object")
            continue
        for key, value in entry.items():
            if key in DECLARATIONS:
                if not isinstance(value, bool):
                    problems.append(f"video {name!r}: {key!r} must be true or false")
            elif key not in VIDEO_FILES:
                problems.append(f"video {name!r}: unknown field {key!r}")
            elif not isinstance(value, str) or not value:
                problems.append(f"video {name!r}: {key!r} must be a path in quotes")
        problems += [f"video {name!r}: {key!r} is missing" for key in ("text", "video") if key not in entry]
    if problems:
        raise UserError(f"{path}:\n  " + "\n  ".join(problems))
    return Project(folder.name, folder, data, entries)


def parse_text(path: Path) -> tuple[str, str, list[str]]:
    """Title, description and tags from a file in the format of assets/video.example.md."""
    text = read_text(path)
    match = re.fullmatch(r"\s*(?:# [^\n]*\n\s*)?\*\*Title:\*\*([^\n]*)\n\s*"
                         r"\*\*Description:\*\*(.*?)\n\s*\*\*Tags:\*\*([^\n]*)(.*)", text, re.DOTALL)
    if not match:
        missing = [part for part in ("Title", "Description", "Tags") if f"**{part}:**" not in text]
        reason = f"missing {', '.join(f'**{part}:**' for part in missing)}" if missing else (
            "**Title:**, **Description:** and **Tags:** must each start a line, in this order, "
            "with the title on one line")
        raise UserError(f"{path}: {reason}")
    title, description, tags, rest = (part.strip() for part in match.groups())
    if rest:
        raise UserError(f"{path}: text after the **Tags:** line: {rest.splitlines()[0]!r}. "
                        "Tags must be on one line, and nothing may follow.")
    return title, description, [tag.strip() for tag in tags.split(",") if tag.strip()]


# ---------- checks ----------

def text_errors(video: Video) -> list[str]:
    """Texts that YouTube would refuse or change."""
    errors = []
    if not video.title:
        errors.append("the title is empty")
    if len(video.title) > MAX_TITLE:
        errors.append(f"title has {len(video.title)} characters, limit {MAX_TITLE}")
    if len(video.description) > MAX_DESCRIPTION:
        errors.append(f"description has {len(video.description)} characters, limit {MAX_DESCRIPTION}")
    if re.search(r"[<>]", video.title + video.description):
        errors.append("title or description contains < or >, which YouTube refuses")
    if tags_length(video.tags) > MAX_TAGS:
        errors.append(f"tags take {tags_length(video.tags)} characters, limit {MAX_TAGS}")
    dropped = [tag for tag in video.tags if len(tag) > MAX_TAG or len(tag) == 1 and ord(tag) < 256]
    if dropped:
        errors.append(f"YouTube drops tags with one character or more than {MAX_TAG}: {dropped}")
    if len({tag.lower() for tag in video.tags}) != len(video.tags):
        errors.append("the same tag is listed twice")
    return errors


def tags_length(tags: list[str]) -> int:
    """YouTube counts separators, and quotation marks around tags with spaces."""
    return sum(len(tag) + (2 if " " in tag else 0) for tag in tags) + max(0, len(tags) - 1)


def check_video(video: Video) -> tuple[list[str], list[str]]:
    """Errors, which stop an upload, and warnings, which don't."""
    errors, warnings = text_errors(video), []
    if re.search(r"\*\*|\]\(|`|^#+ |TODO|@@", video.title + "\n" + video.description, re.MULTILINE):
        warnings.append("the title or description contains Markdown or a placeholder; YouTube shows it as plain text")
    missing = [path for path in (video.video, video.subtitles, video.thumbnail) if path and not path.is_file()]
    if missing:
        return errors + [f"file not found: {path}" for path in missing], warnings
    try:
        length = media_length(video.video)
    except UserError as error:
        errors.append(str(error))
        length = None
    if length is not None:
        warnings += chapter_warnings(video.description, length)
        if video.subtitles:
            check_subtitles(video.subtitles, length, errors, warnings)
    if video.thumbnail:
        check_thumbnail(video.thumbnail, errors, warnings)
    return errors, warnings


def check_project(project: Project, names: list[str]) -> dict[str, tuple[Video | None, list[str], list[str]]]:
    """Check the named videos, and that no other video of the project has the same title."""
    require_ffprobe()
    results, titles = {}, {}
    for name in project.entries:
        try:
            video = project.video(name)
        except UserError as error:
            if name in names:
                results[name] = (None, [str(error)], [])
            continue
        titles.setdefault(video.title, []).append(name)
        if name in names:
            results[name] = (video, *check_video(video))
    for same in titles.values():
        for name in same:
            if len(same) > 1 and name in results:
                results[name][1].append(f"videos {', '.join(same)} have the same title")
    return {name: results[name] for name in names}


def require_ffprobe() -> None:
    if not shutil.which("ffprobe"):
        raise UserError("ffprobe not found. Install ffmpeg: 'brew install ffmpeg' on macOS, "
                        "'sudo apt install ffmpeg' on Debian or Ubuntu.")


def media_length(path: Path) -> float:
    """Length of a video file in seconds."""
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type", "-of", "json", str(path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    try:
        data = json.loads(result.stdout)
        if result.returncode == 0 and any(s.get("codec_type") == "video" for s in data["streams"]):
            return float(data["format"]["duration"])
    except (ValueError, KeyError):
        pass
    raise UserError(f"{path} is not a playable video file")


def chapter_warnings(description: str, length: float) -> list[str]:
    starts = []
    for time in re.findall(r"^(\d+(?::\d\d){1,2}) \S", description, re.MULTILINE):
        seconds = 0
        for part in time.split(":"):
            seconds = seconds * 60 + int(part)
        starts.append(seconds)
    if starts and (len(starts) < 3 or starts[0] != 0
                   or any(end - start < 10 for start, end in zip(starts, starts[1:] + [length]))):
        return ["YouTube won't show chapters: they need a start at 0:00, at least three entries, "
                "rising times and 10 seconds each"]
    return []


def check_subtitles(path: Path, length: float, errors: list[str], warnings: list[str]) -> None:
    if path.stat().st_size > MAX_SUBTITLES:
        errors.append("the subtitles are larger than 20 MB")
        return
    try:
        ends = re.findall(r"--> *(\d+):(\d\d):(\d\d),(\d{3})", read_text(path))
    except UserError as error:
        errors.append(str(error))
        return
    if not ends:
        errors.append("no SRT times found in the subtitles (expected 00:00:01,000 --> 00:00:03,000)")
        return
    end = max(int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000 for h, m, s, ms in ends)
    if end > length + 0.5:
        errors.append(f"the subtitles end at {end:.0f} s, but the video at {length:.0f} s")
    elif end < length - 60:
        warnings.append(f"the subtitles stop {length - end:.0f} s before the end of the video")


def image_type(path: Path) -> str | None:
    with open(path, "rb") as file:
        head = file.read(8)
    if head == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    return "image/jpeg" if head[:3] == b"\xff\xd8\xff" else None


def check_thumbnail(path: Path, errors: list[str], warnings: list[str]) -> None:
    kind = image_type(path)
    if not kind:
        errors.append("the thumbnail is not a PNG or JPEG file")
    if path.stat().st_size > MAX_THUMBNAIL:
        errors.append("the thumbnail is larger than 50 MB")
    if kind == "image/png":
        with open(path, "rb") as file:
            head = file.read(24)
        width, height = struct.unpack(">II", head[16:24]) if len(head) == 24 else (0, 0)
        if not width or not height:
            errors.append("the thumbnail is damaged")
        elif width < 1280 or abs(width / height - 16 / 9) > 0.01:
            warnings.append(f"the thumbnail is {width} x {height}; YouTube recommends 1280 x 720 or larger, 16:9")
