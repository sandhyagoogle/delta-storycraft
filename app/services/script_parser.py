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

MAX_SCRIPT_UPLOAD_BYTES = 2 * 1024 * 1024  # 2 MB raw upload cap
MAX_DOCX_UNCOMPRESSED_BYTES = 5 * 1024 * 1024  # 5 MB uncompressed zip-bomb cap
MAX_DOCX_ENTRIES = 200
MAX_SCRIPT_CHARS = 30_000
MIN_SCRIPT_CHARS = 15

ALLOWED_SCRIPT_EXTENSIONS = frozenset({".txt", ".md", ".fountain", ".docx", ".fdx"})

_UNSAFE_XML_TOKENS = (
    b"<!doctype",
    b"<!entity",
    b"http://www.w3.org/2001/xinclude",
    b"<xi:include",
)

_SCENE_HEADING_RE = re.compile(
    r"^\s*(?:#{1,3}\s*)?(?:INT\.|EXT\.|INT\./EXT\.|I/E\.|SCENE\s+\d+|ACT\s+[IVX0-9]+|BEAT\s+\d+)",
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


def _infer_title_and_premise(text: str, safe_filename: str) -> tuple[str, str, int]:
    """Derive a clean film title, concise premise summary, and estimated scene count."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    stem = os.path.splitext(safe_filename)[0]
    fallback_title = re.sub(r"[_\-]+", " ", stem).strip().title()[:80] or "Uploaded Script Film"

    suggested_title = fallback_title
    # Check Fountain/Markdown title header first (e.g., "Title: Foo" or "# Foo")
    for ln in lines[:5]:
        m_title = re.match(r"^(?:title\s*:\s*|#\s+)(.+)$", ln, re.IGNORECASE)
        if m_title:
            cand = m_title.group(1).strip(" *#_\"'")
            if 2 <= len(cand) <= 100:
                suggested_title = cand
                break

    # Count explicit scene headings or paragraph beats
    heading_count = sum(1 for ln in lines if _SCENE_HEADING_RE.match(ln))
    if heading_count >= 2:
        estimated_scenes = min(12, heading_count)
    else:
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if len(p.strip()) >= 20]
        estimated_scenes = max(3, min(10, len(paragraphs) or 4))

    # Build a crisp 1-2 sentence premise summary (<= 360 chars) for the project premise field
    body_lines = [
        ln
        for ln in lines
        if not re.match(r"^(?:title|author|credit|draft|date|contact)\s*:", ln, re.IGNORECASE)
        and not ln.startswith("#")
    ]
    summary_source = " ".join(body_lines[:6]) if body_lines else " ".join(lines[:4])
    summary_source = re.sub(r"\s+", " ", summary_source).strip()
    if len(summary_source) > 360:
        cut = summary_source[:360].rsplit(" ", 1)[0].rstrip(" ,;:")
        suggested_premise = f"{cut}..."
    else:
        suggested_premise = summary_source or f"Film adapted from uploaded script '{suggested_title}'."

    return suggested_title, suggested_premise, estimated_scenes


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
    suggested_title, suggested_premise, est_scenes = _infer_title_and_premise(clean_text, safe_name)

    return ParsedScript(
        filename=safe_name,
        format=fmt,
        text=clean_text,
        suggested_title=suggested_title,
        suggested_premise=suggested_premise,
        word_count=words,
        estimated_scenes=est_scenes,
        truncated=truncated,
    )
