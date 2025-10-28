from __future__ import annotations

import logging
import os
from typing import List, Optional, Dict

from youtube_transcript_api import (
    YouTubeTranscriptApi,
    TranscriptsDisabled,
    NoTranscriptFound,
    VideoUnavailable,
)
import requests
from requests.exceptions import SSLError
import html
import re
from yt_dlp import YoutubeDL
from yt_dlp.utils import std_headers as YTDLP_STD_HEADERS
import xml.etree.ElementTree as ET

from app.utils.helpers import extract_youtube_video_id, condense_whitespace


logger = logging.getLogger(__name__)


def _join_transcript(transcript_parts: List[dict]) -> str:
    text = " ".join(part.get("text", "").replace("\n", " ") for part in transcript_parts)
    return condense_whitespace(text)


def get_transcript_from_url(youtube_url: str) -> Optional[str]:
    """Fetch transcript as plain text for a YouTube URL.

    Strategy order:
    1) Direct EN via get_transcript
    2) Manually created EN via list_transcripts().find_manually_created_transcript
    3) Auto-generated EN via list_transcripts().find_generated_transcript
    4) Translate any transcript to EN
    5) Fallback: any transcript (first available)

    Returns None if not available or on errors.
    """
    video_id = extract_youtube_video_id(youtube_url)
    if not video_id:
        logger.debug("extract_youtube_video_id failed for URL: %s", youtube_url)
        return None

    try:
        # 1) Direct EN via simple API
        try:
            proxies = _env_proxies()
            parts = YouTubeTranscriptApi.get_transcript(video_id, languages=["en", "en-US", "en-GB"], proxies=proxies)
            if parts:
                return _join_transcript(parts)
        except (NoTranscriptFound, TranscriptsDisabled, VideoUnavailable) as e:
            logger.debug("Direct EN transcript not found for %s: %s", video_id, e)
        except SSLError as e:
            logger.warning("SSL error fetching transcript for %s: %s", video_id, e)
            # Fall back to yt-dlp if SSL issues occur
            yt = _fetch_transcript_with_ytdlp(youtube_url)
            if yt:
                return yt
            # Try timedtext endpoint as lightweight fallback
            tt = _fetch_timedtext(video_id)
            if tt:
                return tt
            # continue to other fallbacks

        # 2/3/4/5) Explore via list_transcripts
        try:
            proxies = _env_proxies()
            transcripts = YouTubeTranscriptApi.list_transcripts(video_id, proxies=proxies)

            # 2) Manually created EN
            try:
                manual_en = transcripts.find_manually_created_transcript(["en", "en-US", "en-GB"]).fetch()
                if manual_en:
                    return _join_transcript(manual_en)
            except Exception as e:
                logger.debug("No manual EN transcript for %s: %s", video_id, e)

            # 3) Auto-generated EN
            try:
                gen_en = transcripts.find_generated_transcript(["en", "en-US", "en-GB"]).fetch()
                if gen_en:
                    return _join_transcript(gen_en)
            except Exception as e:
                logger.debug("No generated EN transcript for %s: %s", video_id, e)

            # 4) Translate any transcript to EN
            for tr in transcripts:
                try:
                    translated = tr.translate("en").fetch()
                    if translated:
                        return _join_transcript(translated)
                except Exception:
                    continue

            # 5) Fallback: first available transcript without translation
            for tr in transcripts:
                try:
                    fetched = tr.fetch()
                    if fetched:
                        return _join_transcript(fetched)
                except Exception:
                    continue
        except SSLError as e:
            logger.warning("SSL error listing transcripts for %s: %s", video_id, e)
            yt = _fetch_transcript_with_ytdlp(youtube_url)
            if yt:
                return yt
            tt = _fetch_timedtext(video_id)
            if tt:
                return tt
        except Exception as e:
            logger.debug("list_transcripts failed for %s: %s", video_id, e)

    except (TranscriptsDisabled, NoTranscriptFound, VideoUnavailable) as e:
        logger.debug("Transcript unavailable for %s: %s", video_id, e)
        return None
    except SSLError as e:
        logger.warning("SSL error accessing YouTube for %s: %s", video_id, e)
        yt = _fetch_transcript_with_ytdlp(youtube_url)
        if yt:
            return yt
        tt = _fetch_timedtext(video_id)
        if tt:
            return tt
        return None
    except Exception as e:
        logger.debug("Unexpected transcript error for %s: %s", video_id, e)
        return None

    return None


def _choose_caption_track(tracks: Dict[str, List[Dict]] , preferred_langs: List[str]) -> Optional[Dict]:
    """Pick a caption entry from yt-dlp's subtitles dict by language and preferred extensions."""
    if not tracks:
        return None
    exts = ["vtt", "srt", "srv3", "json3", "ttml"]
    for lang in preferred_langs:
        if lang in tracks and tracks[lang]:
            # prefer our ext order
            for ext in exts:
                for entry in tracks[lang]:
                    if entry.get("ext") == ext:
                        return entry
            # else pick first
            return tracks[lang][0]
    # no preferred language; pick any available
    for entries in tracks.values():
        if entries:
            return entries[0]
    return None


def _parse_vtt_or_srt(text: str) -> str:
    lines = []
    for line in text.splitlines():
        l = line.strip()
        if not l:
            continue
        if l.startswith("WEBVTT"):
            continue
        if re.search(r"\d{2}:\d{2}:\d{2}\.\d{3}\s+--\>\s+\d{2}:\d{2}:\d{2}\.\d{3}", l):
            continue
        if re.search(r"\d{2}:\d{2}:\d{2},\d{3}\s+--\>\s+\d{2}:\d{2}:\d{2},\d{3}", l):
            continue
        if l.isdigit():  # SRT cue number
            continue
        lines.append(l)
    return condense_whitespace(" ".join(lines))


def _strip_tags(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    return condense_whitespace(text)


def _fetch_transcript_with_ytdlp(youtube_url: str) -> Optional[str]:
    """Fallback using yt-dlp to get subtitles when youtube-transcript-api fails (e.g., SSL issues).

    This may ignore certificate verification (nocheckcertificate) as a last resort to work around
    enterprise MITM proxies. Consider configuring a proper CA bundle in production instead.
    """
    proxy_url = os.getenv("HTTPS_PROXY") or os.getenv("HTTP_PROXY")
    ydl_opts = {
        "quiet": True,
        "skip_download": True,
        "writesubtitles": True,
        "writeautomaticsub": True,
        "nocheckcertificate": True,
        "geo_bypass": True,
        "no_warnings": True,
    }
    if proxy_url:
        ydl_opts["proxy"] = proxy_url
    try:
        with YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(youtube_url, download=False)
        # Prefer real subtitles, then auto captions
        subs = info.get("subtitles") or {}
        autos = info.get("automatic_captions") or {}
        entry = _choose_caption_track(subs, ["en", "en-US", "en-GB"]) or _choose_caption_track(autos, ["en", "en-US", "en-GB"])
        if not entry:
            return None
        url = entry.get("url")
        ext = entry.get("ext", "").lower()
        if not url:
            return None
        # Ignore cert verification as ytdlp opted to
        headers = {
            **YTDLP_STD_HEADERS,
            "Accept-Language": "en-US,en;q=0.9",
        }
        resp = requests.get(url, timeout=60, verify=False, headers=headers)
        if resp.status_code != 200:
            return None
        data = resp.text
        if ext in {"vtt", "srt"}:
            return _parse_vtt_or_srt(data)
        # For xml/json-based caption formats, strip tags and entities
        return _strip_tags(data)
    except Exception as e:
        logger.debug("yt-dlp fallback failed for %s: %s", youtube_url, e)
        return None


def _env_proxies() -> Optional[dict]:
    p = {}
    if os.getenv("HTTPS_PROXY"):
        p["https"] = os.getenv("HTTPS_PROXY")
    if os.getenv("HTTP_PROXY"):
        p["http"] = os.getenv("HTTP_PROXY")
    return p or None


def _fetch_timedtext(video_id: str) -> Optional[str]:
    """Use YouTube's timedtext endpoint directly to retrieve captions.

    This tries a set of English locales and returns cleaned text.
    """
    preferred_langs = ["en", "en-US", "en-GB"]
    proxies = _env_proxies()

    def fetch_track(lang: str, name: Optional[str] = None, tlang: Optional[str] = None) -> Optional[str]:
        params = {"lang": lang, "v": video_id}
        if name:
            params["name"] = name
        if tlang:
            params["tlang"] = tlang
        try:
            resp = requests.get(
                "https://video.google.com/timedtext",
                params=params,
                timeout=30,
                verify=False,
                headers={
                    **YTDLP_STD_HEADERS,
                    "Accept-Language": "en-US,en;q=0.9",
                },
                proxies=proxies,
            )
            if resp.status_code != 200 or not resp.text.strip():
                return None
            root = ET.fromstring(resp.text)
            texts = []
            for node in root.findall("text"):
                t = node.text or ""
                t = html.unescape(t)
                t = _strip_tags(t)
                if t:
                    texts.append(t)
            if texts:
                return condense_whitespace(" ".join(texts))
        except Exception:
            return None
        return None

    # First, request list of available caption tracks
    try:
        resp = requests.get(
            "https://video.google.com/timedtext",
            params={"type": "list", "v": video_id},
            timeout=30,
            verify=False,
            headers={
                **YTDLP_STD_HEADERS,
                "Accept-Language": "en-US,en;q=0.9",
            },
            proxies=proxies,
        )
        if resp.status_code == 200 and resp.text.strip():
            root = ET.fromstring(resp.text)
            tracks = root.findall("track")
            # Prefer direct English tracks
            for lang in preferred_langs:
                for track in tracks:
                    if track.attrib.get("lang_code") == lang:
                        name = track.attrib.get("name")
                        res = fetch_track(lang=lang, name=name)
                        if res:
                            return res
            # Try translating other tracks to English if marked translateable
            for track in tracks:
                if track.attrib.get("translateable") == "true":
                    orig_lang = track.attrib.get("lang_code")
                    name = track.attrib.get("name")
                    res = fetch_track(lang=orig_lang or "", name=name, tlang="en")
                    if res:
                        return res
            # Fallback: fetch first available track
            for track in tracks:
                lang = track.attrib.get("lang_code") or ""
                name = track.attrib.get("name")
                res = fetch_track(lang=lang, name=name)
                if res:
                    return res
    except Exception:
        pass

    # Direct attempt for preferred languages (in case list action blocked)
    for lang in preferred_langs:
        res = fetch_track(lang=lang)
        if res:
            return res

    return None
