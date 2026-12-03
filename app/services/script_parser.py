"""Hardened server-side parser for uploaded film scripts (.txt, .md, .fountain, .docx, .fdx).

Security controls enforced:
- Strict file-extension allow-list (.txt, .md, .fountain, .docx, .fdx)
- Hard upload size cap (2 MB) and extracted text length cap (30,000 chars)
- Filename sanitization via os.path.basename() (never written to disk; pure in-memory parsing)
- Binary/null-byte rejection for plain-text scripts
- ZIP magic-byte, zip-slip traversal, entry-count, and uncompressed zip-bomb guards for .docx
- Explicit DTD / ENTITY / XInclude rejection prior to XML parsing to block XXE & Billion Laughs
"""

from __future__ import annotations

import io
import os
import re
import zipfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

from app.config import ALLOWED_NARRATOR_VOICES, MODEL_PLANNER, VoiceName, get_settings
from app.seed_rules import PACING_TEMPLATES

MAX_SCRIPT_UPLOAD_BYTES = 2 * 1024 * 1024  # 2 MB raw upload cap
MAX_DOCX_UNCOMPRESSED_BYTES = 5 * 1024 * 1024  # 5 MB uncompressed zip-bomb cap
MAX_DOCX_ENTRIES = 200
MAX_SCRIPT_CHARS = 30_000
MIN_SCRIPT_CHARS = 15
MAX_SCRIPT_SCENES = 30

ALLOWED_SCRIPT_EXTENSIONS = frozenset({".txt", ".md", ".fountain", ".docx", ".fdx"})

PacingTemplateId = Literal[
    "historical_mini_doc",
    "fable_legend",
    "educational_explainer",
    "brand_story",
    "craft_storybook",
    "claymation_explainer",
    "vox_collage_doc",
    "painted_oil_film",
    "microdrama_series",
    "beat_synced_brand_ad",
    "faceless_2d_explainer",
    "comic_panel_storyboard",
    "anime_character_action",
    "app_promo_remix",
    "science_fiction",
]

_UNSAFE_XML_TOKENS = (
    b"<!doctype",
    b"<!entity",
    b"http://www.w3.org/2001/xinclude",
    b"<xi:include",
)

# Matches screenplay sluglines like "INT. BRIDGE - NIGHT", "**EXT. ORBIT**", "13. INT./EXT. AIRLOCK"
_SLUGLINE_RE = re.compile(
    r"^[#>*_\-\[\(\s]*(?:\d+[A-Z]?[\.\)\:\-]\s*)?(?:INT\.?/EXT\.?|EXT\.?/INT\.?|INT\.|EXT\.|I/E\.)\s+.+$",
    re.IGNORECASE,
)

# Matches explicit numbered or named scene headings like "Scene 1:", "### SCENE 13 — FINALE", "**Scene 4**", "[Beat 2]"
# Excludes pipe-delimited cue summary table rows such as "Scene 1 | 00:00 - 00:02 | ..."
_EXPLICIT_SCENE_LABEL_RE = re.compile(
    r"^[#>*_\-\[\(\s]*(?:SCENE|BEAT)\s+(?:\d+[A-Z]?|ONE|TWO|THREE|FOUR|FIVE|SIX|SEVEN|EIGHT|NINE|TEN|ELEVEN|TWELVE|THIRTEEN|FOURTEEN|FIFTEEN|SIXTEEN|SEVENTEEN|EIGHTEEN|NINETEEN|TWENTY)\b(?![^\n]*\|).*$",
    re.IGNORECASE,
)

# Matches nested shot headings inside a Scene like "SHOT 1.1: FAIR VERONA", "  Shot 2: Close-up", "### SHOT 3.2 — Reverse"
_EXPLICIT_SHOT_LABEL_RE = re.compile(
    r"^[#>*_\-\[\(\s]*SHOT\s+\d+(?:\.\d+)?[A-Z]?\b(?![^\n]*\|).*$",
    re.IGNORECASE,
)

# Matches timestamped segment headers like "[00:00 - 00:10] (10 sec) *** INTERMITTENT MUSIC BREAK 1 ***"
_TIMESTAMP_SEGMENT_RE = re.compile(
    r"^\s*\[\s*\d{1,2}:\d{2}\s*-\s*\d{1,2}:\d{2}\s*\]\s*(?:\(\s*\d+\s*sec\s*\))?\s*(?:\*{2,3}|SCENE|VOICEOVER|NARRATION|INTERVIEW|HOST|DIALOGUE|MUSIC).+$",
    re.IGNORECASE,
)

# Matches trailing summary/cue tables where scene parsing must stop
_TRAILING_SUMMARY_RE = re.compile(
    r"^\s*(?:INTERMITTENT\s+MUSIC\s+CUE\s+SUMMARY|MUSIC\s+CUE\s+SUMMARY|GOOGLE\s+FLOW\s+MUSIC\s+PROMPT|PRODUCTION\s+SUMMARY)\b",
    re.IGNORECASE,
)

# Matches act headers only as a fallback when no scene/slugline headings exist
_ACT_HEADING_RE = re.compile(
    r"^[#>*_\-\[\(\s]*ACT\s+(?:[IVX]+|\d+)\b(?![^\n]*\|).*$",
    re.IGNORECASE,
)

_CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


@dataclass
class ParsedScript:
    filename: str
    format: str
    text: str
    suggested_title: str
    suggested_premise: str
    word_count: int
    estimated_scenes: int
    truncated: bool
    explicit_scene_count: int = 0
    scene_outline: list[str] | None = None


def _clean_heading_text(line: str) -> str:
    return re.sub(r"^[#>*_\-\s]+", "", line or "").strip(" *_#[]")


def extract_script_scene_blocks(text: str) -> list[dict[str, Any]]:
    """Split a script into renderable shot/scene blocks (supporting nested SCENE -> SHOT hierarchies and flat SCENE lists)."""
    all_lines = (text or "").splitlines()
    if not all_lines:
        return []

    # Truncate trailing cue summary tables (e.g. "INTERMITTENT MUSIC CUE SUMMARY") so summary rows aren't counted as scenes
    stop_idx = len(all_lines)
    for idx, ln in enumerate(all_lines):
        if _TRAILING_SUMMARY_RE.match(ln.strip()):
            stop_idx = idx
            break
    raw_lines = all_lines[:stop_idx]

    # Pass 0: Detect true 2-level hierarchy — parent SCENE headers containing nested SHOT headings (e.g. SHOT 1.1, SHOT 1.2)
    explicit_scene_markers: list[tuple[int, str]] = []
    explicit_shot_markers: list[tuple[int, str]] = []
    for idx, ln in enumerate(raw_lines):
        stripped = ln.strip()
        if not stripped or "|" in stripped:
            continue
        if _EXPLICIT_SHOT_LABEL_RE.match(stripped):
            explicit_shot_markers.append((idx, _clean_heading_text(stripped)[:140]))
        elif _EXPLICIT_SCENE_LABEL_RE.match(stripped):
            explicit_scene_markers.append((idx, _clean_heading_text(stripped)[:140]))

    if len(explicit_shot_markers) >= 2:
        # Build parent scene metadata lookup (every SCENE line before each SHOT inherits as its parent set/blocking container)
        parent_scenes: list[dict[str, Any]] = []
        for s_ord, (s_idx, s_heading) in enumerate(explicit_scene_markers, start=1):
            next_scene_line = explicit_scene_markers[s_ord][0] if s_ord < len(explicit_scene_markers) else len(raw_lines)
            first_shot_after = next((sh_idx for sh_idx, _ in explicit_shot_markers if s_idx < sh_idx < next_scene_line), next_scene_line)
            preamble = raw_lines[s_idx + 1 : first_shot_after]
            p_set = ""
            p_blocking = ""
            p_lighting = ""
            for pl in preamble:
                m_set = re.match(r"^\s*(?:SET|LOCATION)\s*:\s*(.+)$", pl, re.IGNORECASE)
                m_blk = re.match(r"^\s*(?:BLOCKING|STAGING|LIGHTING\s*&\s*BLOCKING)\s*:\s*(.+)$", pl, re.IGNORECASE)
                m_lgt = re.match(r"^\s*LIGHTING\s*:\s*(.+)$", pl, re.IGNORECASE)
                if m_set:
                    p_set = m_set.group(1).strip()[:160]
                elif m_blk:
                    p_blocking = m_blk.group(1).strip()[:800]
                elif m_lgt:
                    p_lighting = m_lgt.group(1).strip()[:300]
            clean_title = re.sub(r"^\s*(?:SCENE|BEAT)\s+\d+[A-Z]?\s*[:\-–—]\s*", "", s_heading, flags=re.IGNORECASE).strip() or s_heading
            parent_scenes.append(
                {
                    "start_line": s_idx,
                    "end_line": next_scene_line,
                    "scene_number": s_ord,
                    "title": clean_title[:140],
                    "set_name": p_set,
                    "blocking_notes": p_blocking,
                    "lighting_state": p_lighting,
                }
            )

        blocks: list[dict[str, Any]] = []
        per_scene_counter: dict[int, int] = {}
        for i, (sh_start, sh_heading) in enumerate(explicit_shot_markers[:MAX_SCRIPT_SCENES]):
            next_shot_line = explicit_shot_markers[i + 1][0] if i + 1 < len(explicit_shot_markers) else len(raw_lines)
            parent = next((ps for ps in parent_scenes if ps["start_line"] < sh_start < ps["end_line"]), None)
            end_line = min(next_shot_line, parent["end_line"]) if parent else next_shot_line
            body = "\n".join(raw_lines[sh_start + 1 : end_line]).strip()
            p_num = parent["scene_number"] if parent else 1
            per_scene_counter[p_num] = per_scene_counter.get(p_num, 0) + 1
            m_cont = re.search(
                r"^\s*CONTINUITY\s*:\s*(establish|cut_anchor|continuous_start_frame|independent)\b",
                body,
                re.IGNORECASE | re.MULTILINE,
            )
            shot_cont = m_cont.group(1).lower() if m_cont else ""
            blocks.append(
                {
                    "heading": sh_heading,
                    "body": body,
                    "parent_scene_number": p_num,
                    "parent_scene_title": parent["title"] if parent else "",
                    "parent_set": parent["set_name"] if parent else "",
                    "parent_blocking": parent["blocking_notes"] if parent else "",
                    "parent_lighting": parent["lighting_state"] if parent else "",
                    "shot_index_in_scene": per_scene_counter[p_num],
                    "continuity_mode": shot_cont,
                }
            )
        return blocks

    # Pass 2: Look for timestamped top-level segment blocks (e.g. "[00:00 - 00:08] (8 sec) VOICEOVER SEGMENT 1")
    # Ignore indented sub-beats inside a SCENE block (like "  [00:00 - 00:02] (2 sec) *** INTERMITTENT MUSIC BREAK ***")
    timestamp_markers: list[tuple[int, str]] = []
    for idx, ln in enumerate(raw_lines):
        if ln.startswith("  ") or ln.startswith("\t"):
            continue
        stripped = ln.strip()
        if stripped and _TIMESTAMP_SEGMENT_RE.match(stripped):
            timestamp_markers.append((idx, _clean_heading_text(stripped)[:140]))

    # Pass 3: Standard INT./EXT. screenplay sluglines
    slugline_markers: list[tuple[int, str]] = []
    for idx, ln in enumerate(raw_lines):
        stripped = ln.strip()
        if stripped and _SLUGLINE_RE.match(stripped):
            slugline_markers.append((idx, _clean_heading_text(stripped)[:140]))

    # Choose the authoritative top-level scene demarcation scheme without double-counting nested lines:
    chosen: list[tuple[int, str]] = []
    if len(timestamp_markers) >= 2 and len(timestamp_markers) > len(explicit_scene_markers):
        chosen = timestamp_markers
    elif len(explicit_scene_markers) >= 2:
        chosen = explicit_scene_markers
    elif len(slugline_markers) >= 2:
        chosen = slugline_markers
    else:
        act_markers = [
            (idx, _clean_heading_text(ln.strip())[:140])
            for idx, ln in enumerate(raw_lines)
            if ln.strip() and "|" not in ln and _ACT_HEADING_RE.match(ln.strip())
        ]
        if len(act_markers) >= 2:
            chosen = act_markers

    if len(chosen) < 2:
        return []

    blocks = []
    for i, (start_idx, heading) in enumerate(chosen[:MAX_SCRIPT_SCENES]):
        end_idx = chosen[i + 1][0] if i + 1 < len(chosen) else len(raw_lines)
        body = "\n".join(raw_lines[start_idx + 1 : end_idx]).strip()
        blocks.append({"heading": heading, "body": body})
    return blocks


def count_explicit_script_scenes(text: str) -> int:
    """Return the exact number of explicitly demarcated scenes in a script (0 if unstructured prose)."""
    return len(extract_script_scene_blocks(text))


def sanitize_script_filename(filename: str) -> str:
    """Return a clean basename free of traversal sequences and control characters."""
    raw = (filename or "script.txt").replace("\\", "/")
    base = os.path.basename(raw)
    base = _CONTROL_CHAR_RE.sub("", base).strip()
    if not base or base in (".", ".."):
        return "script.txt"
    return base[:120]


def _guard_safe_xml_bytes(xml_bytes: bytes) -> None:
    """Block DTDs, external entities (XXE), entity expansion bombs, and XInclude before XML parsing."""
    lowered = xml_bytes.lower()
    for tok in _UNSAFE_XML_TOKENS:
        if tok in lowered:
            raise ValueError("Uploaded XML/DOCX contains disallowed DTD, entity, or XInclude declarations.")


def _normalize_script_text(raw_text: str) -> tuple[str, bool]:
    """Normalize line endings, strip dangerous control chars, and enforce length bounds."""
    text = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    text = _CONTROL_CHAR_RE.sub("", text)
    # Collapse excessive blank lines (3+ -> 2) while preserving paragraph & screenplay structure
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    truncated = False
    if len(text) > MAX_SCRIPT_CHARS:
        text = text[:MAX_SCRIPT_CHARS].rstrip()
        truncated = True
    return text, truncated


def _extract_plain_text(raw_bytes: bytes) -> str:
    if b"\x00" in raw_bytes:
        raise ValueError("Plain-text script appears to contain binary data.")
    try:
        return raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            decoded = raw_bytes.decode("latin-1")
        except UnicodeDecodeError as exc:
            raise ValueError("Unable to decode script text as UTF-8.") from exc
        printable = sum(1 for ch in decoded if ch.isprintable() or ch in "\n\r\t")
        if not decoded or (printable / len(decoded)) < 0.92:
            raise ValueError("Uploaded file does not appear to be valid readable text.")
        return decoded


def _extract_docx_text(raw_bytes: bytes) -> str:
    if not raw_bytes.startswith(b"PK\x03\x04"):
        raise ValueError("Uploaded .docx file has an invalid ZIP header.")
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw_bytes), "r")
    except zipfile.BadZipFile as exc:
        raise ValueError("Uploaded .docx file is corrupted or not a valid DOCX archive.") from exc

    with zf:
        infos = zf.infolist()
        if len(infos) > MAX_DOCX_ENTRIES:
            raise ValueError("Uploaded .docx archive contains too many entries.")
        total_uncompressed = 0
        has_doc_xml = False
        for info in infos:
            norm = info.filename.replace("\\", "/")
            if norm.startswith("/") or ".." in norm.split("/"):
                raise ValueError("Uploaded .docx archive contains an unsafe file path.")
            total_uncompressed += max(0, info.file_size)
            if total_uncompressed > MAX_DOCX_UNCOMPRESSED_BYTES:
                raise ValueError("Uploaded .docx exceeds the maximum uncompressed size limit.")
            if norm == "word/document.xml":
                has_doc_xml = True

        if not has_doc_xml:
            raise ValueError("Uploaded .docx file is missing word/document.xml.")

        xml_bytes = zf.read("word/document.xml")

    _guard_safe_xml_bytes(xml_bytes)
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as exc:
        raise ValueError("Failed to parse XML content inside .docx file.") from exc

    # WordprocessingML paragraph (<w:p>) and text (<w:t>) extraction without external entity resolution
    w_ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    paragraphs: list[str] = []
    for p in root.iter(f"{w_ns}p"):
        runs = [t.text for t in p.iter(f"{w_ns}t") if t.text]
        line = "".join(runs).strip()
        if line:
            paragraphs.append(line)
    return "\n\n".join(paragraphs)


def _extract_fdx_text(raw_bytes: bytes) -> str:
    """Parse Final Draft (.fdx) XML screenplay safely into structured plain text."""
    _guard_safe_xml_bytes(raw_bytes)
    try:
        root = ET.fromstring(raw_bytes)
    except ET.ParseError as exc:
        raise ValueError("Uploaded .fdx file is not valid Final Draft XML.") from exc

    if not root.tag.lower().endswith("finaldraft"):
        raise ValueError("Uploaded .fdx file does not have a valid FinalDraft root element.")

    lines: list[str] = []
    for para in root.iter():
        if not para.tag.lower().endswith("paragraph"):
            continue
        ptype = (para.attrib.get("Type") or "").strip()
        texts = [t.text for t in para.iter() if t.tag.lower().endswith("text") and t.text]
        content = "".join(texts).strip()
        if not content:
            continue
        if ptype.lower() == "scene heading":
            lines.append(f"\n{content.upper()}")
        elif ptype.lower() == "character":
            lines.append(f"\n{content.upper()}:")
        else:
            lines.append(content)
    return "\n".join(lines).strip()


def _infer_title_and_premise(text: str, safe_filename: str) -> tuple[str, str, int, int, list[str]]:
    """Derive a clean film title, concise premise summary, estimated scene count, explicit count, and scene outline."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    stem = os.path.splitext(safe_filename)[0]
    fallback_title = re.sub(r"[_\-]+", " ", stem).strip().title()[:80] or "Uploaded Script Film"

    suggested_title = fallback_title
    # Check Fountain/Markdown title header first (e.g., "Title: Foo" or "# Foo")
    for ln in lines[:5]:
        m_title = re.match(r"^(?:title\s*:\s*|#\s+)(.+)$", ln, re.IGNORECASE)
        if m_title:
            cand = m_title.group(1).strip(" *#_\"'")
            if 2 <= len(cand) <= 100 and not _EXPLICIT_SCENE_LABEL_RE.match(cand) and not _SLUGLINE_RE.match(cand):
                suggested_title = cand
                break

    # Extract explicit scene headings (honoring up to MAX_SCRIPT_SCENES = 30 without compressing!)
    scene_blocks = extract_script_scene_blocks(text)
    explicit_scene_count = len(scene_blocks)
    scene_outline = [b["heading"] for b in scene_blocks]
    if explicit_scene_count >= 2:
        estimated_scenes = explicit_scene_count
    else:
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if len(p.strip()) >= 20]
        estimated_scenes = max(3, min(MAX_SCRIPT_SCENES, len(paragraphs) or 4))

    # Build a crisp 1-2 sentence premise summary (<= 360 chars) for the project premise field
    body_lines = [
        ln
        for ln in lines
        if not re.match(r"^(?:title|author|credit|draft|date|contact|logline)\s*:", ln, re.IGNORECASE)
        and not ln.startswith("#")
    ]
    # Prefer an explicit Logline: / Premise: header if the script includes one
    logline_match = None
    for ln in lines[:12]:
        m_log = re.match(r"^(?:logline|premise|synopsis)\s*:\s*(.+)$", ln, re.IGNORECASE)
        if m_log:
            logline_match = m_log.group(1).strip(" *\"'")
            break
    summary_source = logline_match or (" ".join(body_lines[:6]) if body_lines else " ".join(lines[:4]))
    summary_source = re.sub(r"\s+", " ", summary_source).strip()
    if len(summary_source) > 360:
        cut = summary_source[:360].rsplit(" ", 1)[0].rstrip(" ,;:")
        suggested_premise = f"{cut}..."
    else:
        suggested_premise = summary_source or f"Film adapted from uploaded script '{suggested_title}'."

    return suggested_title, suggested_premise, estimated_scenes, explicit_scene_count, scene_outline


def parse_uploaded_script(raw_bytes: bytes, filename: str) -> ParsedScript:
    """Validate and extract plain script text from an uploaded .txt, .md, .fountain, .docx, or .fdx file."""
    if not raw_bytes:
        raise ValueError("Uploaded script file is empty.")
    if len(raw_bytes) > MAX_SCRIPT_UPLOAD_BYTES:
        raise ValueError(f"Script file exceeds the {MAX_SCRIPT_UPLOAD_BYTES // (1024 * 1024)} MB upload limit.")

    safe_name = sanitize_script_filename(filename)
    _, ext = os.path.splitext(safe_name.lower())
    if ext not in ALLOWED_SCRIPT_EXTENSIONS:
        allowed_str = ", ".join(sorted(ALLOWED_SCRIPT_EXTENSIONS))
        raise ValueError(f"Unsupported script file type '{ext or 'none'}'. Allowed formats: {allowed_str}.")

    if ext == ".docx":
        extracted = _extract_docx_text(raw_bytes)
        fmt = "docx"
    elif ext == ".fdx":
        extracted = _extract_fdx_text(raw_bytes)
        fmt = "fdx"
    else:
        extracted = _extract_plain_text(raw_bytes)
        fmt = ext.lstrip(".")

    clean_text, truncated = _normalize_script_text(extracted)
    if len(clean_text) < MIN_SCRIPT_CHARS:
        raise ValueError(f"Uploaded script is too short (at least {MIN_SCRIPT_CHARS} characters of text required).")

    words = len(re.findall(r"\b[\w']+\b", clean_text))
    suggested_title, suggested_premise, est_scenes, explicit_cnt, outline = _infer_title_and_premise(clean_text, safe_name)

    return ParsedScript(
        filename=safe_name,
        format=fmt,
        text=clean_text,
        suggested_title=suggested_title,
        suggested_premise=suggested_premise,
        word_count=words,
        estimated_scenes=est_scenes,
        truncated=truncated,
        explicit_scene_count=explicit_cnt,
        scene_outline=outline,
    )


class ScriptIntelligenceResponse(BaseModel):
    suggested_title: str = Field(description="Clean, evocative film title extracted or refined from the script (<=80 chars).")
    suggested_premise: str = Field(description="Concise 1-2 sentence logline summarizing the story, protagonist, and stakes (<=300 chars).")
    suggested_pacing_template: PacingTemplateId = Field(
        description=(
            "Best-matching StoryCraft playbook ID for this script's genre and format: "
            "science_fiction, microdrama_series, craft_storybook, claymation_explainer, vox_collage_doc, "
            "painted_oil_film, anime_character_action, comic_panel_storyboard, beat_synced_brand_ad, "
            "app_promo_remix, faceless_2d_explainer, historical_mini_doc, fable_legend, educational_explainer, or brand_story."
        )
    )
    suggested_audience: str = Field(description="Concise target audience label (e.g. 'Sci-fi audiences (Teens & Adults)', 'Kids & Families', 'Developers & Builders').")
    suggested_aspect_ratio: Literal["16:9", "9:16"] = Field(
        default="16:9",
        description="'16:9' for widescreen cinema/docs/explainers, or '9:16' only if script explicitly targets vertical mobile/Reels/Shorts/TikTok.",
    )
    suggested_narrator_voice: VoiceName = Field(
        default="Charon",
        description="Best-fit Gemini 3.8 Flash TTS voice from the 30 official studio voices matching this script's genre and tone.",
    )
    detected_tone: str = Field(default="", description="Short 3-6 word tone & genre feel (e.g. 'Atmospheric hard sci-fi suspense').")
    detected_characters: list[str] = Field(default_factory=list, description="Up to 6 primary character names found in the script.")


def _compute_recommended_script_duration(scene_count: int, template_id: str) -> int:
    tpl = PACING_TEMPLATES.get(template_id, PACING_TEMPLATES["historical_mini_doc"])
    per_scene = int(tpl.get("scene_duration_target_sec") or 10)
    raw_sec = max(30, scene_count * per_scene)
    # Round cleanly to nearest 5 seconds, clamped inside CreateProjectRequest bounds [30, 600]
    rounded = int(round(raw_sec / 5.0) * 5)
    return max(30, min(600, rounded))


def _parse_explicit_header_fields(text: str) -> dict[str, str]:
    """Read optional top-of-script metadata headers (TITLE, PLAYBOOK, STYLE, LOGLINE, AUDIENCE, ASPECT RATIO, NARRATOR VOICE)."""
    out: dict[str, str] = {}
    for ln in (text or "").splitlines()[:25]:
        s = ln.strip()
        if not s or set(s) <= {"=", "-", "*"}:
            continue
        m = re.match(
            r"^(title|playbook|style|genre|logline|premise|audience|aspect\s*ratio|narrator\s*voice|runtime)\s*:\s*(.+)$",
            s,
            re.IGNORECASE,
        )
        if m:
            k = re.sub(r"\s+", "_", m.group(1).strip().lower())
            out[k] = m.group(2).strip(" *\"'")
    return out


def infer_script_metadata_heuristic(text: str, filename: str = "Pasted Script") -> dict[str, Any]:
    """Fast deterministic script classifier (genre/playbook, exact scene count, duration, audience, aspect, voice)."""
    safe_name = sanitize_script_filename(filename or "Pasted Script")
    clean_text, truncated = _normalize_script_text(text)
    words = len(re.findall(r"\b[\w']+\b", clean_text))
    title, premise, est_scenes, explicit_cnt, outline = _infer_title_and_premise(clean_text, safe_name)
    hdr = _parse_explicit_header_fields(clean_text)

    if hdr.get("title"):
        title = hdr["title"][:100]
    if hdr.get("logline") or hdr.get("premise"):
        premise = (hdr.get("logline") or hdr.get("premise") or premise)[:360]

    low = clean_text.lower()
    style_hint = f"{hdr.get('playbook', '')} {hdr.get('style', '')} {hdr.get('genre', '')}".lower().strip()

    # Direct Playbook ID match if the script explicitly names one (e.g., "PLAYBOOK: science_fiction")
    explicit_tpl: Optional[str] = None
    if hdr.get("playbook"):
        raw_pb = hdr["playbook"].strip().lower().split()[0].strip("()[]")
        if raw_pb in PACING_TEMPLATES:
            explicit_tpl = raw_pb
        else:
            for tid, meta in PACING_TEMPLATES.items():
                if tid in hdr["playbook"].lower() or meta["name"].lower() in hdr["playbook"].lower():
                    explicit_tpl = tid
                    break
    if not explicit_tpl and style_hint:
        style_map = [
            ("science_fiction", ("science fiction", "sci-fi", "scifi")),
            ("app_promo_remix", ("screencast", "app promo", "ui promo", "product demo", "software tutorial")),
            ("faceless_2d_explainer", ("motion graphics", "whiteboard", "2d explainer", "infographic")),
            ("vox_collage_doc", ("vox", "paper collage", "collage doc")),
            ("claymation_explainer", ("claymation", "stop-motion")),
            ("craft_storybook", ("storybook", "felt", "paper cutout")),
            ("painted_oil_film", ("painted", "oil film", "gouache")),
            ("anime_character_action", ("anime", "sakuga")),
            ("comic_panel_storyboard", ("comic", "graphic novel")),
            ("beat_synced_brand_ad", ("brand ad", "commercial")),
            ("microdrama_series", ("thriller", "microdrama", "tragedy", "period drama", "vlog", "talking head", "drama")),
            ("historical_mini_doc", ("documentary", "mini-doc", "historical")),
        ]
        for tid, hints in style_map:
            if any(h in style_hint for h in hints):
                explicit_tpl = tid
                break

    # Weighted keyword scoring across StoryCraft's 15 playbooks/templates
    keyword_rules: list[tuple[str, tuple[str, ...], str, str, str]] = [
        (
            "science_fiction",
            (
                "sci-fi", "science fiction", "space station", "orbital", "starship", "spaceship", "airlock",
                "exoplanet", "kepler", "astronaut", "comms bay", "observation deck", "telemetry", "thrusters",
                "hyperdrive", "cryo", "colony", "android", "hologram", "ai core", "deep space", "alien",
                "nebula", "wormhole", "mars", "lunar", "mission log", "zero-g", "hull breach", "reactor core",
            ),
            "Sci-fi audiences (Teens & Adults)",
            "Alnilam",
            "Atmospheric science-fiction cinema",
        ),
        (
            "anime_character_action",
            (
                "anime", "sakuga", "katana", "sensei", "shonen", "mecha", "dojo", "shinobi",
                "cel-shaded", "spirit blade", "kaiju", "manga",
            ),
            "Anime & action fans (Teens & Young Adults)",
            "Fenrir",
            "High-energy anime action saga",
        ),
        (
            "comic_panel_storyboard",
            (
                "comic book", "graphic novel", "halftone", "panel 1", "panel 2", "vigilante",
                "superhero", "masked hero", "inked", "speech bubble",
            ),
            "Graphic-novel & adventure fans",
            "Fenrir",
            "Bold graphic-novel motion",
        ),
        (
            "claymation_explainer",
            (
                "claymation", "stop-motion", "plasticine", "clay figure", "sculpted clay",
            ),
            "Curious learners (All ages)",
            "Puck",
            "Playful stop-motion explainer",
        ),
        (
            "vox_collage_doc",
            (
                "vox", "newsprint", "collage", "editorial documentary", "cut-out", "halftone archive",
            ),
            "Documentary & journalism viewers",
            "Kore",
            "Editorial paper-collage documentary",
        ),
        (
            "craft_storybook",
            (
                "felt", "storybook", "bedtime", "once upon a time", "paper cutout", "woodland",
                "little fox", "knitted", "fable", "children's story",
            ),
            "Kids & Families",
            "Sulafat",
            "Warm handmade storybook tale",
        ),
        (
            "painted_oil_film",
            (
                "oil painting", "gouache", "brushwork", "painterly", "watercolor", "impasto",
            ),
            "Art-house & cinema lovers",
            "Vindemiatrix",
            "Poetic hand-painted cinema",
        ),
        (
            "app_promo_remix",
            (
                "app launch", "dashboard", "ui screen", "saas", "download the app", "workflow",
                "click deploy", "sign up free", "mobile app", "product demo", "software",
            ),
            "Tech & product buyers",
            "Leda",
            "Kinetic software promo",
        ),
        (
            "beat_synced_brand_ad",
            (
                "commercial", "brand spot", "tagline", "product shot", "bottle", "pour",
                "espresso", "sneaker", "fragrance", "shop now",
            ),
            "Brand & consumer audiences",
            "Zephyr",
            "Sensory beat-synced commercial",
        ),
        (
            "faceless_2d_explainer",
            (
                "how it works", "did you know", "step 1", "step 2", "infographic", "2d explainer",
                "microservice", "algorithm", "let's break down", "three reasons",
            ),
            "Curious learners & professionals",
            "Leda",
            "Crisp 2D visual explainer",
        ),
        (
            "microdrama_series",
            (
                "cliffhanger", "betrayal", "divorce", "heir", "billionaire", "secret affair",
                "episode 1", "microdrama", "revenge", "confrontation", "detective", "noir", "thriller",
            ),
            "Drama & thriller audiences (Adults)",
            "Charon",
            "High-tension dramatic short",
        ),
        (
            "fable_legend",
            (
                "kingdom", "sword", "dragon", "wizard", "castle", "prophecy", "ancient myth",
                "enchanted", "sorcerer", "knight", "legend of",
            ),
            "Fantasy & adventure fans (All ages)",
            "Orus",
            "Mythic fantasy legend",
        ),
        (
            "historical_mini_doc",
            (
                "century", "1783", "1800", "1900", "historical", "inventor", "archive",
                "expedition", "revolution", "documentary", "biography",
            ),
            "History & documentary viewers",
            "Charon",
            "Measured historical documentary",
        ),
    ]

    best_tpl = "historical_mini_doc"
    best_score = 0
    best_audience = "All ages"
    best_voice = "Charon"
    best_tone = "Cinematic storytelling"

    for tpl_id, keywords, aud, voice, tone in keyword_rules:
        score = sum(1 for kw in keywords if kw in low)
        if score > best_score:
            best_score = score
            best_tpl = tpl_id
            best_audience = aud
            best_voice = voice
            best_tone = tone

    if explicit_tpl:
        best_tpl = explicit_tpl
        for tpl_id, _kws, aud, voice, tone in keyword_rules:
            if tpl_id == explicit_tpl:
                best_audience = aud
                best_voice = voice
                best_tone = tone
                break

    if hdr.get("audience"):
        best_audience = hdr["audience"][:120]
    if hdr.get("narrator_voice"):
        cand_v = hdr["narrator_voice"].split()[0].strip("(),")
        if cand_v in ALLOWED_NARRATOR_VOICES:
            best_voice = cand_v

    # If script looks like dramatic dialogue screenplay with INT./EXT. and no specialized genre matched, prefer microdrama_series
    if not explicit_tpl and best_score == 0 and explicit_cnt >= 2:
        best_tpl = "microdrama_series"
        best_audience = "General cinema audiences"
        best_voice = "Charon"
        best_tone = "Dramatic narrative film"

    hdr_aspect = hdr.get("aspect_ratio", "")
    if "9:16" in hdr_aspect:
        aspect_ratio = "9:16"
    elif "16:9" in hdr_aspect:
        aspect_ratio = "16:9"
    else:
        aspect_ratio = (
            "9:16"
            if any(tok in low for tok in ("9:16", "vertical video", "tiktok", "instagram reel", "youtube short"))
            else "16:9"
        )
    tpl_meta = PACING_TEMPLATES.get(best_tpl, PACING_TEMPLATES["historical_mini_doc"])
    rec_dur = _compute_recommended_script_duration(est_scenes, best_tpl)

    # Extract uppercase screenplay speaker cues if present (e.g., "MARA:", "COMMANDER CHEN")
    char_candidates: list[str] = []
    skip_speakers = {"INT", "EXT", "NARRATOR", "VO", "V.O", "HOST", "SCENE", "ACT", "CUT TO", "FADE IN", "FADE OUT", "TITLE", "MUSIC", "SFX", "SOUND"}
    for m in re.finditer(r"^\s*([A-Z][A-Z0-9 '\-]{1,24})\s*(?:\([^)]+\))?\s*:", clean_text, re.MULTILINE):
        cname = m.group(1).strip().title()
        if cname.upper() not in skip_speakers and cname not in char_candidates:
            char_candidates.append(cname)
        if len(char_candidates) >= 6:
            break

    scene_label = f"{explicit_cnt} scenes" if explicit_cnt >= 2 else f"~{est_scenes} scenes"
    return {
        "filename": safe_name,
        "text": clean_text,
        "word_count": words,
        "truncated": truncated,
        "suggested_title": title,
        "suggested_premise": premise,
        "suggested_pacing_template": best_tpl,
        "suggested_pacing_template_name": tpl_meta["name"],
        "suggested_audience": best_audience,
        "suggested_aspect_ratio": aspect_ratio,
        "suggested_narrator_voice": best_voice,
        "explicit_scene_count": explicit_cnt,
        "estimated_scenes": est_scenes,
        "suggested_duration_sec": rec_dur,
        "detected_tone": best_tone,
        "detected_characters": char_candidates,
        "scene_outline": outline,
        "detection_summary": f"{tpl_meta['name']} • {scene_label} • ~{rec_dur}s",
    }


def analyze_script_intelligence(text: str, filename: str = "Pasted Script") -> dict[str, Any]:
    """Intelligently analyze an uploaded or pasted script to detect genre/playbook, true scene count, duration, audience, aspect, and voice."""
    base = infer_script_metadata_heuristic(text, filename=filename)
    if get_settings().is_mock_mode:
        return base

    try:
        from app.services.gemini_client import gemini_service

        playbook_catalog = "\n".join(
            f"- `{tid}` ({meta['name']}): {meta['description']}"
            for tid, meta in PACING_TEMPLATES.items()
        )
        scene_note = (
            f"Deterministic parser detected {base['explicit_scene_count']} explicit scene headings."
            if base["explicit_scene_count"] >= 2
            else f"No explicit numbered scene headings; estimated ~{base['estimated_scenes']} beats."
        )
        prompt = f"""Analyze this film script and classify its best StoryCraft setup details accurately.
Filename: {base['filename']}
{scene_note}

Available StoryCraft Playbooks (choose the SINGLE best-matching `suggested_pacing_template` ID):
{playbook_catalog}

Script excerpt:
\"\"\"
{base['text'][:12000]}
\"\"\"

Rules:
- Pick `science_fiction` for space stations, orbital thrillers, starships, AI/cyberpunk, exoplanets, or futuristic sci-fi scripts.
- Pick the exact playbook matching the script's genre, medium, and storytelling grammar.
- Extract the script's true clean Title, a crisp 1-2 sentence logline Premise, Audience, Aspect Ratio (`16:9` unless explicitly vertical/mobile), best Gemini narrator voice from the 30 studio voices, tone, and up to 6 main character names."""
        res = gemini_service.generate_structured(
            prompt,
            ScriptIntelligenceResponse,
            model=MODEL_PLANNER,
            fast=True,
            thinking_level="MINIMAL",
        )
        data = res.model_dump()
        tpl_id = data.get("suggested_pacing_template") or base["suggested_pacing_template"]
        if tpl_id not in PACING_TEMPLATES:
            tpl_id = base["suggested_pacing_template"]
        tpl_meta = PACING_TEMPLATES[tpl_id]
        voice = data.get("suggested_narrator_voice") or base["suggested_narrator_voice"]
        if voice not in ALLOWED_NARRATOR_VOICES:
            voice = base["suggested_narrator_voice"]
        est_scenes = base["explicit_scene_count"] if base["explicit_scene_count"] >= 2 else base["estimated_scenes"]
        rec_dur = _compute_recommended_script_duration(est_scenes, tpl_id)
        scene_label = f"{base['explicit_scene_count']} scenes" if base["explicit_scene_count"] >= 2 else f"~{est_scenes} scenes"
        return {
            **base,
            "suggested_title": (data.get("suggested_title") or base["suggested_title"]).strip()[:100],
            "suggested_premise": (data.get("suggested_premise") or base["suggested_premise"]).strip()[:360],
            "suggested_pacing_template": tpl_id,
            "suggested_pacing_template_name": tpl_meta["name"],
            "suggested_audience": (data.get("suggested_audience") or base["suggested_audience"]).strip()[:120],
            "suggested_aspect_ratio": data.get("suggested_aspect_ratio") or base["suggested_aspect_ratio"],
            "suggested_narrator_voice": voice,
            "suggested_duration_sec": rec_dur,
            "detected_tone": (data.get("detected_tone") or base["detected_tone"]).strip()[:120],
            "detected_characters": [c.strip()[:60] for c in (data.get("detected_characters") or base["detected_characters"]) if c and c.strip()][:6],
            "detection_summary": f"{tpl_meta['name']} • {scene_label} • ~{rec_dur}s",
        }
    except Exception:
        return base
