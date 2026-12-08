#!/usr/bin/env python3
"""Bounded, reproducible acquisition of real art, direct media, and evidence.

Only HTTPS is fetched. No browser automation, JavaScript, stream extraction,
generation, or rights approval is performed. An existing download is reused only
when its URL, byte count, and SHA-256 match its .source.json sidecar. Use a new
output path/directory to capture a newer version; old evidence is not overwritten.
Set ARTWORK_SHORTS_CONTACT to your contact email for the API User-Agent headers.
Run one acquisition process at a time (requests are throttled to one per second).
"""

from __future__ import annotations

import argparse
import hashlib
import html
import http.client
import json
import math
import os
from pathlib import Path
import re
import socket
import sys
import tempfile
import time
from datetime import datetime, timezone
from html.parser import HTMLParser
from typing import Any, Callable
import urllib.error
import urllib.parse
import urllib.request
import warnings


MET_API = "https://collectionapi.metmuseum.org/public/collection"
AIC_API = "https://api.artic.edu/api/v1"
COMMONS_API = "https://commons.wikimedia.org/w/api.php"
CC0_URL = "https://creativecommons.org/publicdomain/zero/1.0/"
MET_TERMS = "https://www.metmuseum.org/policies/terms-and-conditions"
AIC_TERMS = "https://www.artic.edu/image-licensing"
MIB = 1024 * 1024
JSON_LIMIT = 8 * MIB
ART_LIMIT = 100 * MIB
MAX_PIXELS = 80_000_000
SOCKET_TIMEOUT = 20
TRANSFER_TIMEOUT = 90
CHUNK = 64 * 1024
SKILL_ROOT = Path(__file__).resolve().parents[1]
IMAGE_EXTENSIONS = {"JPEG": ".jpg", "PNG": ".png", "TIFF": ".tif", "WEBP": ".webp"}
COMMONS_MIMES = {"image/jpeg": ".jpg", "image/png": ".png", "image/tiff": ".tif", "image/webp": ".webp"}
BLOCKED_MEDIA_HOSTS = ("youtube.com", "youtu.be", "youtube-nocookie.com", "googlevideo.com")


class AcquireError(Exception):
    """A safe, user-facing failure that does not include remote response text."""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


def output_path(value: str | Path) -> Path:
    path = Path(value).expanduser().resolve()
    if path == SKILL_ROOT or SKILL_ROOT in path.parents:
        raise AcquireError("Save work products in a project directory outside the installed skill.")
    return path


def atomic_bytes(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(prefix="." + path.name + ".", suffix=".part", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def write_json(path: Path, data: Any) -> str:
    payload = (json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")
    atomic_bytes(path, payload)
    return hashlib.sha256(payload).hexdigest()


def valid_url(url: str, *, media: bool = False) -> str:
    if not isinstance(url, str) or len(url) > 16_384 or any(ord(ch) < 32 or ord(ch) == 127 for ch in url):
        raise AcquireError("Invalid URL; use a complete HTTPS URL without control characters.")
    try:
        parsed = urllib.parse.urlsplit(url)
        host = parsed.hostname
        port = parsed.port
    except ValueError as exc:
        raise AcquireError("Malformed HTTPS URL.") from exc
    if parsed.scheme.lower() != "https" or not host or parsed.username is not None or parsed.password is not None:
        raise AcquireError("Only HTTPS URLs without embedded credentials are supported.")
    if port is not None and not 1 <= port <= 65535:
        raise AcquireError("Invalid URL port.")
    if media:
        host = host.lower().rstrip(".")
        if any(host == blocked or host.endswith("." + blocked) for blocked in BLOCKED_MEDIA_HOSTS):
            raise AcquireError("Stream extraction is unsupported. Supply an authorized direct media file URL.")
        if parsed.path.lower().endswith((".m3u8", ".m3u", ".mpd")):
            raise AcquireError("Playlist/stream extraction is unsupported. Supply a direct media file URL.")
    return urllib.parse.urlunsplit(parsed._replace(fragment=""))


def safe_host(url: str) -> str:
    """Never put a signed query, path token, or response body into diagnostics."""
    return urllib.parse.urlsplit(url).hostname or "remote host"


def query_url(base: str, params: dict[str, Any]) -> str:
    return base + "?" + urllib.parse.urlencode(params)


def sidecar(path: Path) -> Path:
    return path.with_name(path.name + ".source.json")


class Redirects(urllib.request.HTTPRedirectHandler):
    max_redirections = 4
    max_repeats = 2

    def __init__(self, throttle: Callable[[], None], media: bool):
        super().__init__()
        self.throttle = throttle
        self.media = media

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        newurl = valid_url(newurl, media=self.media)
        self.throttle()
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class Client:
    """Serial HTTPS client with bounded reads, atomic writes, and verified cache."""

    def __init__(self) -> None:
        self.last_request = 0.0
        contact = os.environ.get("ARTWORK_SHORTS_CONTACT", "").strip()
        if any(ord(ch) < 32 or ord(ch) == 127 for ch in contact) or len(contact) > 200:
            raise AcquireError("ARTWORK_SHORTS_CONTACT must be a short, single-line contact value.")
        self.user_agent = "artwork-shorts/1.0 (personal art research" + ("; " + contact if contact else "") + ")"

    def throttle(self) -> None:
        delay = 1.05 - (time.monotonic() - self.last_request)
        if delay > 0:
            time.sleep(delay)
        self.last_request = time.monotonic()

    def fetch(self, url: str, path: Path, *, max_bytes: int,
              kind: str, validator: Callable[[Path], Any] | None = None) -> dict:
        url = valid_url(url, media=kind in ("media", "image"))
        path = output_path(path)
        meta_path = sidecar(path)
        if path.exists() or meta_path.exists():
            if not path.is_file() or not meta_path.is_file():
                raise AcquireError("Output or sidecar already exists without its matching file; choose a new output path.")
            try:
                if meta_path.stat().st_size > MIB:
                    raise ValueError("oversized sidecar")
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
                matches = (meta["request_url"] == url and meta["bytes"] == path.stat().st_size
                           and 0 < meta["bytes"] <= max_bytes and meta["sha256"] == sha256_file(path)
                           and isinstance(meta["retrieved_at"], str))
            except (ValueError, KeyError, TypeError):
                matches = False
            if not matches:
                raise AcquireError("Existing output failed its URL, size, or SHA-256 cache check; choose a new output path.")
            if validator:
                validator(path)
            return {**meta, "cached": True}

        path.parent.mkdir(parents=True, exist_ok=True)
        opener = urllib.request.build_opener(Redirects(self.throttle, kind in ("media", "image")))
        headers = {"User-Agent": self.user_agent, "AIC-User-Agent": self.user_agent, "Accept-Encoding": "identity"}
        headers["Accept"] = "application/json" if kind == "json" else "*/*"
        for attempt in range(2):
            temporary = None
            try:
                self.throttle()
                started = time.monotonic()
                request = urllib.request.Request(url, headers=headers)
                with opener.open(request, timeout=SOCKET_TIMEOUT) as response:
                    if response.getcode() != 200:
                        raise AcquireError("Server did not return a complete HTTP 200 response.")
                    final_url = valid_url(response.geturl(), media=kind in ("media", "image"))
                    content_type = response.headers.get("Content-Type", "").split(";", 1)[0].lower().strip()
                    content_encoding = response.headers.get("Content-Encoding", "identity").lower().strip()
                    if content_encoding not in ("", "identity"):
                        raise AcquireError("Server returned encoded content despite an identity request; no archive was written.")
                    if kind == "json" and content_type and "json" not in content_type and content_type != "text/plain":
                        raise AcquireError("The API returned a non-JSON page, possibly a sign-in or network restriction page.")
                    if kind in ("image", "media") and (content_type.startswith("text/") or
                            "json" in content_type or "xml" in content_type or "javascript" in content_type):
                        raise AcquireError("The URL returned a page/document instead of a direct raster image or media file.")
                    expected = response.headers.get("Content-Length")
                    if expected:
                        try:
                            expected_size = int(expected)
                        except ValueError as exc:
                            raise AcquireError("Server returned an invalid Content-Length.") from exc
                        if expected_size < 0 or expected_size > max_bytes:
                            raise AcquireError("Remote response exceeds the configured download size limit.")
                    else:
                        expected_size = None
                    descriptor, name = tempfile.mkstemp(prefix="." + path.name + ".", suffix=".part", dir=path.parent)
                    temporary = Path(name)
                    digest = hashlib.sha256()
                    total = 0
                    # read1 performs a bounded underlying read; repeated small chunks cannot
                    # keep a transfer alive indefinitely by resetting the socket timeout.
                    reader = getattr(response, "read1", response.read)
                    with os.fdopen(descriptor, "wb") as stream:
                        while True:
                            if time.monotonic() - started > TRANSFER_TIMEOUT:
                                raise AcquireError("Download exceeded the 90-second transfer deadline.")
                            chunk = reader(min(CHUNK, max_bytes - total + 1))
                            if not chunk:
                                break
                            total += len(chunk)
                            if total > max_bytes:
                                raise AcquireError("Remote response exceeds the configured download size limit.")
                            digest.update(chunk)
                            stream.write(chunk)
                        stream.flush()
                        os.fsync(stream.fileno())
                    if not total or (expected_size is not None and total != expected_size):
                        raise AcquireError("Response was empty or truncated; no completed download was written.")
                    if validator:
                        validator(temporary)
                    meta = {"schema_version": 1, "request_url": url, "final_url": final_url,
                            "retrieved_at": utc_now(), "sha256": digest.hexdigest(), "bytes": total,
                            "content_type": content_type, "etag": response.headers.get("ETag", ""),
                            "last_modified": response.headers.get("Last-Modified", ""),
                            "http_status": response.getcode(), "capture_kind": kind}
                    os.replace(temporary, path)
                    temporary = None
                    write_json(meta_path, meta)
                    return {**meta, "cached": False}
            except urllib.error.HTTPError as exc:
                status = exc.code
                retry_after = exc.headers.get("Retry-After", "") if exc.headers else ""
                exc.close()
                if attempt == 0 and status in (429, 502, 503, 504):
                    # Honor short numeric Retry-After values. Long/date values require a
                    # later invocation, rather than holding the task or evading a block.
                    if retry_after and (not retry_after.isdigit() or int(retry_after) > 15):
                        raise AcquireError(f"HTTP {status} from {safe_host(url)}; server requested a later retry.") from None
                    time.sleep(max(2, int(retry_after or "0")))
                    continue
                if status in (401, 403, 407, 451):
                    raise AcquireError(f"Access denied (HTTP {status}) by {safe_host(url)}. The site or workspace network may restrict access; no alternate route was attempted.") from None
                raise AcquireError(f"HTTP {status} from {safe_host(url)}; the request did not complete.") from None
            except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError, http.client.HTTPException):
                raise AcquireError(f"Could not reach {safe_host(url)} within the network/time limits. Check permitted network access or use an official download obtained outside this script; no alternate route was attempted.") from None
            finally:
                if temporary is not None:
                    temporary.unlink(missing_ok=True)
        raise AcquireError("Download did not complete.")

    def json(self, url: str, path: Path) -> tuple[dict, dict]:
        meta = self.fetch(url, path, max_bytes=JSON_LIMIT, kind="json", validator=read_api_json)
        return read_api_json(path), meta


def read_api_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_bytes())
    except (ValueError, UnicodeError) as exc:
        raise AcquireError("API response is not valid JSON; it may be a network restriction page.") from exc
    if not isinstance(data, dict):
        raise AcquireError("Unexpected API response shape; expected a JSON object.")
    if data.get("error"):
        raise AcquireError("Provider returned an API error (possibly rate limiting or an invalid ID); inspect the official API and try later.")
    return data


def inspect_image(path: Path) -> dict:
    try:
        from PIL import Image
        Image.MAX_IMAGE_PIXELS = MAX_PIXELS
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(path) as image:
                if image.format not in IMAGE_EXTENSIONS or getattr(image, "n_frames", 1) != 1:
                    raise AcquireError("Use a single-frame JPEG, PNG, TIFF, or WebP artwork image.")
                width, height = image.size
                if width * height > MAX_PIXELS:
                    raise AcquireError("Image exceeds the 80-megapixel inspection limit.")
                orientation = image.getexif().get(274, 1)
                result = {"width": height if orientation in (5, 6, 7, 8) else width,
                          "height": width if orientation in (5, 6, 7, 8) else height,
                          "encoded_width": width, "encoded_height": height,
                          "exif_orientation": orientation, "format": image.format}
                image.load()
                return result
    except AcquireError:
        raise
    except ImportError as exc:
        raise AcquireError("Pillow is required to inspect artwork images.") from exc
    except Exception as exc:
        raise AcquireError("Raster image could not be safely decoded; no candidate asset was approved.") from exc


def inspect_media(path: Path) -> dict:
    with path.open("rb") as stream:
        head = stream.read(64)
    raster = (head.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n", b"II*\x00", b"MM\x00*"))
              or (head[:4] == b"RIFF" and head[8:12] == b"WEBP"))
    if raster:
        return inspect_image(path)
    direct_media = (head.startswith((b"ID3", b"fLaC", b"OggS", b"\x1aE\xdf\xa3"))
                    or (head[:4] == b"RIFF" and head[8:12] in (b"WAVE", b"AVI "))
                    or (head[:4] == b"FORM" and head[8:12] in (b"AIFF", b"AIFC"))
                    or head[4:8] == b"ftyp"
                    or (len(head) >= 2 and head[0] == 255 and head[1] & 0xE0 == 0xE0))
    if not direct_media:
        raise AcquireError("File signature is not a supported direct audio/video/raster file. Pages, playlists, archives, and executables are not accepted.")
    return {"file_signature_checked": True}


class PlainHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.links: list[str] = []

    def handle_data(self, data):
        self.parts.append(data)

    def handle_starttag(self, tag, attrs):
        if tag in ("br", "p", "div", "li"):
            self.parts.append(" ")
        if tag == "a":
            for key, value in attrs:
                if key == "href" and value and value.startswith(("https://", "http://")):
                    self.links.append(value)


def plain(value: Any) -> str:
    parser = PlainHTML()
    parser.feed(str(value or ""))
    return re.sub(r"\s+", " ", html.unescape("".join(parser.parts))).strip()


def evidence(path: Path, meta: dict, root: Path) -> dict:
    return {"path": path.relative_to(root).as_posix(), "sha256": meta["sha256"],
            "url": meta["request_url"], "retrieved_at": meta["retrieved_at"]}


def rights(basis: str, license_url: str, attribution: str, snapshots: list[dict]) -> dict:
    return {"status": "pending", "basis": basis, "license_url": license_url,
            "commercial_use": False, "derivatives": False, "territory_review": "pending",
            "attribution_required": False, "attribution": attribution, "evidence": snapshots}


def met_candidate(data: dict) -> dict:
    if not isinstance(data, dict) or data.get("isPublicDomain") is not True or not data.get("primaryImage"):
        raise AcquireError("Met artwork is not explicitly public domain with an original image; automatic fetch refused.")
    return {"id": str(data["objectID"]), "title": plain(data.get("title")),
            "artist": plain(data.get("artistDisplayName")), "date_display": plain(data.get("objectDate")),
            "source_url": data.get("objectURL") or f"https://www.metmuseum.org/art/collection/search/{data['objectID']}",
            "image_url": valid_url(data["primaryImage"], media=True),
            "basis": "CC0", "license_url": CC0_URL, "provider_rights_url": MET_TERMS,
            "provider_rights_signal": {"isPublicDomain": True}, "eligible_for_fetch": True}


def aic_candidate(data: dict) -> dict:
    if not isinstance(data, dict) or data.get("is_public_domain") is not True or not data.get("image_id"):
        raise AcquireError("AIC artwork is not explicitly public domain with an image_id; automatic fetch refused.")
    return {"id": str(data["id"]), "title": plain(data.get("title")),
            "artist": plain(data.get("artist_display") or data.get("artist_title")),
            "date_display": plain(data.get("date_display")),
            "source_url": f"https://www.artic.edu/artworks/{data['id']}",
            "image_id": str(data["image_id"]), "basis": "Public-Domain", "license_url": AIC_TERMS,
            "provider_rights_url": AIC_TERMS,
            "provider_rights_signal": {"is_public_domain": True}, "eligible_for_fetch": True}


def commons_pages(data: dict) -> list[dict]:
    pages = data.get("query", {}).get("pages", [])
    if isinstance(pages, dict):
        pages = list(pages.values())
    if not isinstance(pages, list):
        raise AcquireError("Unexpected Commons page list.")
    return sorted((p for p in pages if isinstance(p, dict)), key=lambda p: p.get("index", 0))


def commons_candidate(page: dict) -> dict:
    infos = page.get("imageinfo") or []
    if page.get("ns") != 6 or not infos or not isinstance(infos[0], dict):
        raise AcquireError("Commons record is not an available file with image metadata.")
    info = infos[0]
    ext = info.get("extmetadata") or {}
    if not isinstance(ext, dict) or any(not isinstance(field, dict) for field in ext.values()):
        raise AcquireError("Commons returned malformed per-file rights metadata.")
    value = lambda key: plain((ext.get(key) or {}).get("value", ""))
    label, code, terms, license_url = value("LicenseShortName"), value("License"), value("UsageTerms"), value("LicenseUrl")
    licensing = " ".join((label, code, terms, license_url)).lower()
    restricted = bool(re.search(r"cc[ -]?by|/by(?:-|/)|share[ -]?alike|non[ -]?commercial|no[ -]?derivatives|gfdl|\bgpl\b", licensing))
    creator = value("Artist")
    credit = value("Credit") or value("Source")
    restrictions = value("Restrictions")
    cc0 = (code.lower() in ("cc-zero", "cc0") or re.fullmatch(r"cc0(?:\s+1\.0)?", label.lower()) is not None)
    cc0 = cc0 and re.fullmatch(r"https?://(?:www\.)?creativecommons\.org/publicdomain/zero/1\.0/?", license_url.lower()) is not None
    public_domain = (label.lower() == "public domain" and value("Copyrighted").lower() == "false"
                     and (not code or code.lower() == "pd" or code.lower().startswith("pd-")))
    basis = "CC0" if cc0 else "Public-Domain" if public_domain else ""
    reasons = []
    if restricted or not basis:
        reasons.append("licensing is not an unambiguous CC0/public-domain record")
    if restrictions and restrictions.lower() not in ("none", "no"):
        reasons.append("file lists additional restrictions")
    if not creator or not credit:
        reasons.append("original source/credit or creator metadata is missing")
    if info.get("mime") not in COMMONS_MIMES:
        reasons.append("file is not a supported static raster format")
    if not info.get("url"):
        reasons.append("original file URL is missing")
    source_url = info.get("descriptionurl") or "https://commons.wikimedia.org/wiki/" + urllib.parse.quote(page.get("title", ""))
    source_parser = PlainHTML()
    for key in ("Credit", "Source"):
        source_parser.feed(str((ext.get(key) or {}).get("value", "")))
    return {"id": str(page.get("pageid", "")), "file_title": page.get("title", ""),
            "title": value("ObjectName") or plain(page.get("title", "")).removeprefix("File:"),
            "artist": creator, "date_display": value("DateTimeOriginal") or value("DateTime"),
            "source_url": source_url, "image_url": info.get("url", ""), "mime": info.get("mime", ""),
            "basis": basis, "license_url": license_url or source_url,
            "provider_rights_url": source_url, "original_source_credit": credit,
            "original_source_links": list(dict.fromkeys(source_parser.links)),
            "provider_rights_signal": {"license_short_name": label, "license_code": code,
                                      "usage_terms": terms, "copyrighted": value("Copyrighted"),
                                      "restrictions": restrictions},
            "eligible_for_fetch": not reasons, "eligibility_reason": "; ".join(reasons),
            "provider_file_sha1": info.get("sha1", "")}


def positive_id(value: str) -> str:
    if not re.fullmatch(r"[1-9][0-9]{0,14}", value):
        raise AcquireError("Museum IDs must be positive numeric IDs from search results.")
    return value


def commons_params() -> dict:
    return {"action": "query", "format": "json", "formatversion": 2, "prop": "imageinfo",
            "iiprop": "url|size|mime|sha1|extmetadata", "iilimit": 1, "iiextmetadatalanguage": "en", "maxlag": 5}


def aic_size(info: dict) -> dict:
    """Honor native dimensions, service caps, and AIC's documented size steps."""
    width, height = info.get("width"), info.get("height")
    if type(width) is not int or type(height) is not int or min(width, height) <= 0:
        raise AcquireError("IIIF info.json does not provide positive native dimensions.")
    profile = info.get("profile", [])
    profiles = [info] + [part for part in (profile if isinstance(profile, list) else [profile]) if isinstance(part, dict)]
    cap = min(width, 1686)  # AIC documentation explicitly permits this public-domain size.
    for limits in profiles:
        for key, dimension in (("maxWidth", width), ("maxHeight", height)):
            value = limits.get(key)
            if value is not None:
                if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value) or value <= 0:
                    raise AcquireError("IIIF service returned invalid size restrictions.")
                cap = min(cap, math.floor(width * value / dimension))
        area = limits.get("maxArea")
        if area is not None:
            if not isinstance(area, (int, float)) or isinstance(area, bool) or not math.isfinite(area) or area <= 0:
                raise AcquireError("IIIF service returned an invalid maximum area.")
            cap = min(cap, math.floor(math.sqrt(area * width / height)))
    allowed = [size for size in (112, 200, 400, 600, 800, 843, 1200, 1686) if size <= cap
               and all(size * math.ceil(size * height / width) <= limits["maxArea"]
                       for limits in profiles if limits.get("maxArea") is not None)]
    if not allowed:
        raise AcquireError("Image is too small for a documented AIC size without upscaling.")
    chosen = max(allowed)
    return {"source_width": width, "source_height": height, "requested_width": chosen,
            "documented_public_domain_max_width": 1686,
            "note": "Available service resolution is limited; this is not a claim to an original-size master."}


def search_art(args) -> dict:
    out = output_path(args.out)
    if not args.query.strip() or len(args.query) > 500:
        raise AcquireError("Search query must contain 1–500 characters.")
    client = Client()
    query_key = hashlib.sha256((args.provider + "\n" + args.query + "\n" + str(args.limit)).encode()).hexdigest()[:16]
    evidence_dir = out.parent / (out.stem + ".sources") / query_key
    snapshots, candidates, excluded = [], [], []
    search_path = evidence_dir / "search.json"
    if args.provider == "met":
        url = query_url(MET_API + "/v1.1/search", {"q": args.query, "hasImages": "true", "offset": 0, "limit": args.limit})
        data, meta = client.json(url, search_path)
        snapshots.append(evidence(search_path, meta, out.parent))
        ids = data.get("objectIDs") or []
        if not isinstance(ids, list):
            raise AcquireError("Met search did not return an objectIDs list.")
        for identifier in ids[:args.limit]:
            identifier = positive_id(str(identifier))
            detail_path = evidence_dir / ("object-" + identifier + ".json")
            detail, detail_meta = client.json(MET_API + "/v1/objects/" + identifier, detail_path)
            snapshots.append(evidence(detail_path, detail_meta, out.parent))
            try:
                candidates.append(met_candidate(detail))
            except AcquireError as exc:
                excluded.append({"id": identifier, "reason": str(exc)})
        total = data.get("total")
        scanned = min(len(ids), args.limit)
    elif args.provider == "aic":
        params = {"q": args.query, "limit": args.limit,
                  "fields": ["id", "title", "artist_display", "artist_title", "date_display", "image_id", "is_public_domain"],
                  "query": {"bool": {"filter": [{"term": {"is_public_domain": True}}, {"exists": {"field": "image_id"}}]}}}
        url = query_url(AIC_API + "/artworks/search", {"params": json.dumps(params, separators=(",", ":"))})
        data, meta = client.json(url, search_path)
        snapshots.append(evidence(search_path, meta, out.parent))
        rows = data.get("data", [])
        if not isinstance(rows, list):
            raise AcquireError("AIC search did not return a data list.")
        for row in rows[:args.limit]:
            try:
                candidates.append(aic_candidate(row))
            except AcquireError as exc:
                excluded.append({"id": str(row.get("id", "")), "reason": str(exc)})
        total, scanned = data.get("pagination", {}).get("total"), min(len(rows), args.limit)
    else:
        params = commons_params()
        params.update({"generator": "search", "gsrsearch": args.query, "gsrnamespace": 6, "gsrlimit": args.limit})
        data, meta = client.json(query_url(COMMONS_API, params), search_path)
        snapshots.append(evidence(search_path, meta, out.parent))
        pages = commons_pages(data)[:args.limit]
        for page in pages:
            try:
                candidates.append(commons_candidate(page))
            except AcquireError as exc:
                excluded.append({"id": str(page.get("pageid", "")), "reason": str(exc)})
        total, scanned = None, len(pages)
    for candidate in candidates:
        candidate.update({"provider": args.provider, "rights_status": "pending"})
    record = {"schema_version": 1, "provider": args.provider, "query": args.query,
              "created_at": utc_now(), "limit": args.limit, "scanned": scanned,
              "provider_total": total, "candidates": candidates, "excluded": excluded, "evidence": snapshots,
              "notes": ["Bounded first-page search; excluded records are not replenished.",
                        "Search eligibility does not verify legal rights, territory, or visual safety.",
                        "Cached evidence retains its original retrieval time; use a new output path for fresh evidence."]}
    digest = write_json(out, record)
    return {"ok": True, "command": "search-art", "path": str(out), "sha256": digest,
            "candidates": len(candidates), "eligible_for_fetch": sum(c["eligible_for_fetch"] for c in candidates), "scanned": scanned}


def fetch_art(args) -> dict:
    root = output_path(args.out_dir)
    root.mkdir(parents=True, exist_ok=True)
    client = Client()
    metadata_path = root / "evidence" / "metadata.json"
    image_extension = ".jpg"
    service = None
    if args.provider == "met":
        identifier = positive_id(args.id)
        data, meta = client.json(MET_API + "/v1/objects/" + identifier, metadata_path)
        candidate = met_candidate(data)
    elif args.provider == "aic":
        identifier = positive_id(args.id)
        data, meta = client.json(AIC_API + "/artworks/" + identifier, metadata_path)
        candidate = aic_candidate(data.get("data", {}))
    else:
        params = commons_params()
        if args.id.isdigit():
            params["pageids"] = positive_id(args.id)
        elif args.id.startswith("File:") and 5 < len(args.id) <= 500 and "|" not in args.id:
            params["titles"] = args.id
        else:
            raise AcquireError("Commons ID must be a page ID or the exact File: title.")
        data, meta = client.json(query_url(COMMONS_API, params), metadata_path)
        pages = commons_pages(data)
        if len(pages) != 1:
            raise AcquireError("Commons did not return exactly one file.")
        candidate = commons_candidate(pages[0])
        if not candidate["eligible_for_fetch"]:
            raise AcquireError("Commons automatic fetch refused: " + candidate["eligibility_reason"] + ". Inspect the file page and choose another asset.")
        image_extension = COMMONS_MIMES[candidate["mime"]]
    snapshots = [evidence(metadata_path, meta, root)]
    if args.provider == "aic":
        base = data.get("config", {}).get("iiif_url")
        if not isinstance(base, str):
            raise AcquireError("AIC response does not provide config.iiif_url.")
        image_base = valid_url(base.rstrip("/")) + "/" + urllib.parse.quote(candidate["image_id"], safe="")
        info_path = root / "evidence" / "iiif-info.json"
        info, info_meta = client.json(image_base + "/info.json", info_path)
        snapshots.append(evidence(info_path, info_meta, root))
        service = aic_size(info)
        candidate["image_url"] = image_base + f"/full/{service['requested_width']},/0/default.jpg"
    if args.provider in ("met", "aic") and candidate["id"] != identifier:
        raise AcquireError("Provider returned a different artwork ID; inspect the archived metadata.")
    image_path = root / ("artwork" + image_extension)
    image_meta = client.fetch(candidate["image_url"], image_path, max_bytes=ART_LIMIT, kind="image", validator=inspect_image)
    dimensions = inspect_image(image_path)
    if args.provider == "commons" and candidate.get("provider_file_sha1"):
        provider_hash = candidate["provider_file_sha1"].lower()
        if re.fullmatch(r"[0-9a-f]{40}", provider_hash):
            expected_hash = provider_hash
        elif re.fullmatch(r"[0-9a-z]{1,31}", provider_hash):
            expected_hash = format(int(provider_hash, 36), "040x")
        else:
            raise AcquireError("Commons returned an invalid original-file checksum.")
        digest = hashlib.sha1()
        with image_path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(CHUNK), b""):
                digest.update(chunk)
        if digest.hexdigest() != expected_hash:
            raise AcquireError("Downloaded original file does not match the Commons SHA-1; no candidate was written.")
    if service and (dimensions["encoded_width"] > min(service["source_width"], service["requested_width"])
                    or dimensions["encoded_height"] > min(service["source_height"], math.ceil(
                        service["requested_width"] * service["source_height"] / service["source_width"]))):
        raise AcquireError("IIIF response exceeds reported/requested dimensions; inspect the downloaded file before proceeding.")
    provider_name = {"met": "The Metropolitan Museum of Art", "aic": "Art Institute of Chicago", "commons": "Wikimedia Commons"}[args.provider]
    attribution = " — ".join(v for v in (candidate["title"], candidate["artist"], provider_name, candidate["source_url"]) if v)
    asset = {"schema_version": 1, "provider": args.provider, "id": candidate["id"],
             "title": candidate["title"], "artist": candidate["artist"], "date_display": candidate["date_display"],
             "source_url": candidate["source_url"],
             "image": {"path": image_path.relative_to(root).as_posix(), "sha256": image_meta["sha256"], **dimensions},
             "rights": rights(candidate["basis"], candidate["license_url"], attribution, snapshots),
             "provenance": {key: value for key, value in candidate.items() if key not in ("title", "artist", "date_display")},
             "acquisition": {"retrieved_at": image_meta["retrieved_at"], "image_cached": image_meta["cached"],
                             "image_download_evidence": evidence(image_path, image_meta, root), "iiif_service": service},
             "review_notes": ["Review the actual full image, underlying artwork, reproduction rights, source policy, and relevant territories.",
                              "Museum/API metadata licenses do not make every museum image freely usable.",
                              "This candidate has no policy, editorial, or rights approval. All paths are relative to this asset directory; rebase them when adding to project.json."]}
    asset_path = root / "asset.json"
    preserved = False
    if asset_path.exists():
        # Do not reset a human's subsequent rights edits by rerunning acquisition.
        if asset_path.stat().st_size > JSON_LIMIT:
            raise AcquireError("Existing asset.json is unexpectedly large; choose a new output directory.")
        existing = json.loads(asset_path.read_text(encoding="utf-8"))
        if (not isinstance(existing, dict) or existing.get("provider") != args.provider
                or existing.get("id") != candidate["id"]
                or existing.get("image", {}).get("sha256") != image_meta["sha256"]
                or existing.get("image", {}).get("path") != image_path.name):
            raise AcquireError("Existing asset.json describes different media; choose a new output directory.")
        digest = sha256_file(asset_path)
        preserved = True
    else:
        digest = write_json(asset_path, asset)
    return {"ok": True, "command": "fetch-art", "path": str(asset_path), "sha256": digest,
            "image_path": str(image_path), "image_sha256": image_meta["sha256"],
            "width": dimensions["width"], "height": dimensions["height"],
            "rights_status": "unchanged" if preserved else "pending", "existing_candidate_preserved": preserved}


def download_media(args) -> dict:
    path = output_path(args.out)
    meta = Client().fetch(args.url, path, max_bytes=int(args.max_mb * MIB), kind="media", validator=inspect_media)
    return {"ok": True, "command": "download-media", "path": str(path), "sidecar": str(sidecar(path)),
            "sha256": meta["sha256"], "bytes": meta["bytes"], "cached": meta["cached"],
            "rights_status": "pending", "note": "Direct file downloaded; license, composition, recording, synchronization, and Content ID checks remain required."}


def capture_evidence(args) -> dict:
    path = output_path(args.out)
    meta = Client().fetch(args.url, path, max_bytes=20 * MIB, kind="evidence")
    return {"ok": True, "command": "capture-evidence", "path": str(path), "sidecar": str(sidecar(path)),
            "sha256": meta["sha256"], "bytes": meta["bytes"], "retrieved_at": meta["retrieved_at"], "cached": meta["cached"],
            "note": "Exact HTTP response body archived; linked resources and client-side rendered content are not captured. Inspect the saved page before using it as evidence."}


def bounded_limit(value: str) -> int:
    try:
        result = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("limit must be an integer from 1 to 12") from exc
    if not 1 <= result <= 12:
        raise argparse.ArgumentTypeError("limit must be from 1 to 12")
    return result


def bounded_mb(value: str) -> float:
    try:
        result = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("max-mb must be a number from 0.01 to 512") from exc
    if not math.isfinite(result) or not 0.01 <= result <= 512:
        raise argparse.ArgumentTypeError("max-mb must be from 0.01 to 512")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    search = sub.add_parser("search-art", help="Save a bounded search record and exact API snapshots")
    search.add_argument("--provider", choices=("met", "aic", "commons"), required=True)
    search.add_argument("--query", required=True)
    search.add_argument("--limit", type=bounded_limit, default=6)
    search.add_argument("--out", required=True)
    search.set_defaults(handler=search_art)
    fetch = sub.add_parser("fetch-art", help="Download a candidate raster image and metadata; rights stay pending")
    fetch.add_argument("--provider", choices=("met", "aic", "commons"), required=True)
    fetch.add_argument("--id", required=True)
    fetch.add_argument("--out-dir", required=True)
    fetch.set_defaults(handler=fetch_art)
    media = sub.add_parser("download-media", help="Download a verified legitimate direct file URL; no stream extraction")
    media.add_argument("--url", required=True)
    media.add_argument("--out", required=True)
    media.add_argument("--max-mb", type=bounded_mb, default=100)
    media.set_defaults(handler=download_media)
    capture = sub.add_parser("capture-evidence", help="Archive a license/research HTTP response, URL, timestamp, and SHA-256")
    capture.add_argument("--url", required=True)
    capture.add_argument("--out", required=True)
    capture.set_defaults(handler=capture_evidence)
    args = parser.parse_args(argv)
    try:
        result = args.handler(args)
    except AcquireError as exc:
        print(json.dumps({"ok": False, "command": args.command, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        # Remote bodies/URLs may be present in exception messages. Report the
        # category without dumping response text, tokens, or a traceback.
        print(json.dumps({"ok": False, "command": args.command,
                          "error": f"Local file or provider data error ({type(exc).__name__}); inspect the saved files and output permissions."}), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
