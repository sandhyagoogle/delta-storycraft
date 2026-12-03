"""Deterministic Failure-Rule Prompt Compiler & Audio-First Duration Sizing for Gemini Omni 1.2 Flash."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any, Optional

from app.config import (
    GEMINI_TTS_VOICE_CATALOG,
    MAX_CLIP_DURATION_SEC,
    MAX_OMNI_REFERENCE_IMAGES,
    MAX_OMNI_REFERENCE_VIDEOS_LONG,
    MAX_OMNI_REFERENCE_VIDEOS_SHORT,
    MIN_CLIP_DURATION_SEC,
)
from app.services.skill_registry import get_playbook_compiler_directive

_VOICE_CATALOG_BY_NAME: dict[str, dict[str, str]] = {
    v["name"]: v for v in GEMINI_TTS_VOICE_CATALOG
}
_SPEECH_VERB_PATTERN = (
    r"\b(?:speaks?|speaking|says?|saying|said|replies?|replying|replied|whispers?|whispering|whispered|"
    r"asks?|asking|asked|murmurs?|murmuring|murmured|shouts?|shouting|shouted|answers?|answering|answered|"
    r"exclaims?|exclaiming|exclaimed|calls?|calling|called|tells?|telling|told|adds?|adding|added|"
    r"explains?|explaining|explained|announces?|announcing|announced|declares?|declaring|declared|"
    r"continues?|continuing|continued|greets?|greeting|greeted|warns?|warning|warned|remarks?|remarked)\b"
)
_CHAR_DIALOGUE_RE = re.compile(
    rf"(?:using\s+@\S+|{_SPEECH_VERB_PATTERN}[^.\n]{{0,110}}[\"“][^\"”]{{2,}}[\"”])",
    re.IGNORECASE,
)
_DIALOGUE_QUOTE_RE = re.compile(
    rf"(?:using\s+@[^:\n\"“]{{1,60}}:\s*|{_SPEECH_VERB_PATTERN}[^.\n\"“]{{0,110}})[\"“]([^\"”]{{2,}})[\"”]",
    re.IGNORECASE,
)


def _describe_voice_acoustics(base_voice: str, performance_style: str = "") -> str:
    """Expand a Gemini 30-voice name + custom performance style into a concise acoustic lock for Omni."""
    info = _VOICE_CATALOG_BY_NAME.get((base_voice or "").strip())
    bits: list[str] = []
    if info:
        bits.append(f"{info['gender']}, {info['trait']}, {info['pitch']}")
    perf = sanitize_prompt_text(performance_style or "").rstrip(".")
    if perf:
        bits.append(perf)
    return "; ".join(bits) if bits else "clear natural studio voice"


def extract_character_dialogue_lines(raw_action: str) -> list[str]:
    """Extract exact quoted on-screen character dialogue lines from a scene's action_prompt."""
    if not raw_action:
        return []
    lines: list[str] = []
    for match in _DIALOGUE_QUOTE_RE.finditer(raw_action):
        line = re.sub(r"\s+", " ", (match.group(1) or "")).strip()
        if line:
            lines.append(line)
    return lines


_LEGACY_USING_AT_VOICE_RE = re.compile(
    r"\s*\busing\s+@[^:\n\"“]{1,64}(?=\s*[:\"“])",
    re.IGNORECASE,
)


def _strip_legacy_at_voice_tokens(text: str) -> str:
    """Normalize legacy `using @<Voice Name>:` tokens into clean natural-language speech cues for Gemini Omni."""
    if not text or "@" not in text:
        return text
    cleaned = _LEGACY_USING_AT_VOICE_RE.sub("", text)
    return re.sub(r"[ \t]{2,}", " ", cleaned)


def _scene_has_character_dialogue(raw_action: str, voice_tags: Optional[list[str]] = None) -> bool:
    """Detect whether a scene's shot plan contains on-screen character dialogue."""
    if not raw_action:
        return False
    low = raw_action.lower()
    for tag in voice_tags or ():
        if tag and f"@{tag.lower()}" in low:
            return True
    return bool(_CHAR_DIALOGUE_RE.search(raw_action))


def evaluate_scene_dialogue(
    action_prompt: str,
    narration_text: str = "",
    *,
    voice_tags: Optional[list[str]] = None,
) -> dict[str, Any]:
    """Summarize on-screen character dialogue in a scene and flag narrator overlap."""
    has_dialogue = _scene_has_character_dialogue(action_prompt or "", voice_tags=voice_tags)
    dialogue_lines = extract_character_dialogue_lines(action_prompt or "")
    words = sum(len(re.findall(r"\S+", ln)) for ln in dialogue_lines)
    est_sec = round(words / NARRATION_EST_WPS + (0.4 * max(0, len(dialogue_lines) - 1)), 1) if words > 0 else 0.0
    has_narration = bool((narration_text or "").strip())
    return {
        "has_dialogue": has_dialogue,
        "dialogue_lines": dialogue_lines,
        "dialogue_word_count": words,
        "estimated_dialogue_sec": est_sec,
        "overlap_warning": bool(has_dialogue and has_narration),
    }

# Deprecated tags from older video models that must never reach Gemini Omni 1.2 Flash
DEPRECATED_TAG_RE = re.compile(
    r"<\s*(?:FIRST_FRAME|LAST_FRAME|IMAGE_REF_\d+|VIDEO_REF_\d+)\s*>|\[#\s*Sources[^\]]*\]",
    re.IGNORECASE,
)

# Deterministic Responsible AI visual-hazard softeners (applied to visual descriptions, NEVER quoted dialogue)
_RAI_VISUAL_SUBSTITUTIONS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\b(?:thin\s+(?:vertical\s+)?)?(?:line|streak|trickle|smear)\s+of\s+(?:dried\s+)?blood\b", re.IGNORECASE), "smudge of dark soot"),
    (re.compile(r"\bdried\s+blood\b", re.IGNORECASE), "dark soot smudge"),
    (re.compile(r"\b(?:bloodied|bloody|blood[-\s]?stained|covered\s+in\s+blood)\b", re.IGNORECASE), "soot-smudged and rain-streaked"),
    (re.compile(r"\bbleeding\b", re.IGNORECASE), "rain-streaked"),
    (re.compile(r"\bopen\s+wounds?\b", re.IGNORECASE), "scuffed battle wear"),
    (re.compile(r"\bfresh\s+bruise\b", re.IGNORECASE), "weary shadow"),
    (re.compile(r"\bbruised\s+(left|right)?\s*cheekbone\b", re.IGNORECASE), r"soot-smudged \1 cheekbone"),
    (re.compile(r"\bbruised\s+face\b", re.IGNORECASE), "weary rain-streaked face"),
)

_RAI_HARD_GORE_RE = re.compile(
    r"\b(?:blood|bleeding|open\s+wound|gash|corpse|decapitat\w*|gun\s+pointed\s+at|knife\s+stab\w*|gore|torture)\b",
    re.IGNORECASE,
)
_RAI_LIKENESS_RE = re.compile(
    r"\b(?:looks?\s+like|resembling|likeness\s+of|starring|played\s+by|in\s+the\s+face\s+of)\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?\b"
)
_RAI_PHOTOREAL_STYLE_RE = re.compile(
    r"\b(?:35mm|live[-\s]?action|photorealistic|photo[-\s]?realistic|anamorphic\s+.*cinema|documentary\s+photograph|real[-\s]?world\s+camera)\b",
    re.IGNORECASE,
)
_RAI_STYLIZED_STYLE_RE = re.compile(
    r"\b(?:animated|animation|painterly|illustrated|illustration|storybook|watercolor|gouache|claymation|stop[-\s]?motion|felt|paper|collage|comic|graphic[-\s]?novel|anime|cel[-\s]?shaded|oil\s+painting|vector)\b",
    re.IGNORECASE,
)
_RAI_MINOR_CHAR_RE = re.compile(
    r"\b(?:toddler|infant|baby|schoolboy|schoolgirl|child|kid|"
    r"(?:two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|\d{1,2})[-\s]?year[-\s]?old|"
    r"young\s+(?:boy|girl|child|kid)|little\s+(?:boy|girl))\b",
    re.IGNORECASE,
)


def sanitize_rai_visual_hazards(text: str) -> str:
    """Soften blood/wound visual descriptors into PG-13 cinematic equivalents while preserving quoted speech verbatim."""
    if not text:
        return ""
    # Split around quoted strings so spoken character dialogue is never altered
    segments = re.split(r'("[^"]*"|“[^”]*”)', text)
    for idx in range(0, len(segments), 2):
        seg = segments[idx]
        if not seg:
            continue
        for pat, repl in _RAI_VISUAL_SUBSTITUTIONS:
            seg = pat.sub(repl, seg)
        seg = re.sub(r"\s{2,}", " ", seg)
        segments[idx] = seg
    return "".join(segments).strip()


def lint_scene_rai_risks(
    project: dict[str, Any],
    scene: dict[str, Any],
    scene_assets: list[dict[str, Any]],
) -> list[str]:
    """Return actionable pre-flight Responsible AI warnings before spending a Gemini Omni render call."""
    rai_warnings: list[str] = []
    style_guide = project.get("style_guide") or {}
    style_cfg = project.get("style_config") if isinstance(project.get("style_config"), dict) else {}
    vis_prompt = str((style_cfg.get("visual") or {}).get("prompt") or style_guide.get("visual_style") or "")
    is_photoreal = bool(_RAI_PHOTOREAL_STYLE_RE.search(vis_prompt)) and not bool(_RAI_STYLIZED_STYLE_RE.search(vis_prompt))

    raw_action = str(scene.get("action_prompt") or "")
    # Strip quoted speech before scanning visual descriptions
    visual_only_action = re.sub(r'("[^"]*"|“[^”]*”)', " ", raw_action)
    char_assets = [a for a in scene_assets if a.get("kind") == "character"]
    char_blob = " ".join(
        f"{a.get('name', '')} {a.get('description', '')}" for a in char_assets
    )

    if _RAI_HARD_GORE_RE.search(visual_only_action) or _RAI_HARD_GORE_RE.search(char_blob):
        rai_warnings.append(
            "RAI pre-flight: Detected blood/injury/violence terms in visual descriptions — automatically softened to PG-13 soot/weather scuffs in the compiled prompt to reduce prohibited_content rejections."
        )
    if _RAI_LIKENESS_RE.search(visual_only_action) or _RAI_LIKENESS_RE.search(char_blob):
        rai_warnings.append(
            "RAI pre-flight: Celebrity or real-person likeness phrasing detected — describe original everyday facial traits instead so Vertex AI does not block the clip as 'prominent individuals'."
        )
    if is_photoreal and char_assets and _RAI_MINOR_CHAR_RE.search(char_blob):
        rai_warnings.append(
            "RAI pre-flight: Photorealistic style paired with child/minor character references often trips Vertex AI safety filters — switch Step 2 Visual Style to a stylized illustrated/animated medium."
        )
    elif is_photoreal and any(
        (a.get("character_profile") or {}).get("portrait_media_id") or a.get("media_id")
        for a in char_assets
    ):
        rai_warnings.append(
            "RAI tip: Photorealistic human face references can occasionally trigger Vertex AI's 'prominent individuals' filter — if blocked, use 'Fix Prompt & Retry' or regenerate the portrait with ordinary non-celebrity / stylized craft."
        )
    return rai_warnings

ORDINALS = ("first", "second", "third", "fourth", "fifth", "sixth")


@dataclass
class CompiledScenePrompt:
    compiled_prompt: str
    ordered_asset_ids: list[str]
    ordered_media_ids: list[str]
    applied_rule_count: int
    warnings: list[str]
    ordered_video_media_ids: list[str] = field(default_factory=list)


TTS_LEAD_IN_SEC = 0.25
TTS_BREATH_TAIL_SEC = 0.55
NARRATION_EST_WPS = 1.95
MAX_SAFE_SPOKEN_SEC = round(MAX_CLIP_DURATION_SEC - TTS_LEAD_IN_SEC - 0.35, 1)  # 14.4s inside 15s max Omni clip

# Empirically verified Gemini 3.8 Flash TTS / 2.5 Pro TTS inline vocal tags (STRICTLY angle brackets <...>)
_VOCAL_TAG_TOKENS = (
    r"short\s+pause|medium\s+pause|long\s+pause|pause|"
    r"breath|sigh|gasp|chuckle|laughing|laugh|whispering|whispers|cough|throat-?clearing"
)
VERIFIED_ANGLE_VOCAL_TAG_RE = re.compile(rf"<\s*(?:{_VOCAL_TAG_TOKENS})\s*>", re.IGNORECASE)
SQUARE_VOCAL_TAG_RE = re.compile(rf"\[\s*({_VOCAL_TAG_TOKENS})\s*\]", re.IGNORECASE)
_ANY_VOCAL_TAG_RE = re.compile(rf"(?:<\s*(?:{_VOCAL_TAG_TOKENS})\s*>|\[\s*(?:{_VOCAL_TAG_TOKENS})\s*\])", re.IGNORECASE)

_CANONICAL_TTS_TAG_MAP = {
    "pause": "short pause",
    "medium pause": "short pause",
    "whispers": "whispering",
    "laughing": "laugh",
    "throat clearing": "throat-clearing",
}


def strip_vocal_markup_tags(text: str) -> str:
    """Strip inline TTS vocal tags (<short pause>, <sigh>, <whispering>, etc.) for clean SRT captions, word counts, and Omni prompts."""
    if not text:
        return ""
    cleaned = _ANY_VOCAL_TAG_RE.sub(" ", text)
    cleaned = re.sub(r"\s+([.,!?;:])", r"\1", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def normalize_tts_markup_tags(text: str) -> str:
    """Normalize inline vocal cues to verified Gemini TTS angle-bracket syntax so tags are performed natively and NEVER spoken aloud."""
    if not text:
        return ""

    def _canon(raw_token: str) -> str:
        key = re.sub(r"\s+", " ", raw_token.strip().lower())
        key = _CANONICAL_TTS_TAG_MAP.get(key, key)
        return f"<{key}>"

    out = SQUARE_VOCAL_TAG_RE.sub(lambda m: _canon(m.group(1)), text)
    out = VERIFIED_ANGLE_VOCAL_TAG_RE.sub(lambda m: _canon(m.group(0)[1:-1]), out)
    # Prevent adjacent back-to-back tags without intervening speech/punctuation
    out = re.sub(r"(?:<[^<>]+>\s*){2,}", lambda m: re.findall(r"<[^<>]+>", m.group(0))[0] + " ", out)
    return re.sub(r"\s+", " ", out).strip()


def estimate_vocal_tag_pause_sec(text: str) -> float:
    """Estimate real elapsed seconds added by inline vocal pause/breath tags (<short pause>, <long pause>, <sigh>, etc.)."""
    if not text:
        return 0.0
    total = 0.0
    for m in _ANY_VOCAL_TAG_RE.finditer(text):
        tok = re.sub(r"\s+", " ", m.group(0)[1:-1].strip().lower())
        if "long pause" in tok:
            total += 1.0
        elif tok in ("whispering", "whispers"):
            total += 0.1
        else:
            total += 0.45
    return round(total, 2)


def compute_recommended_duration(
    narration_text: str,
    tts_duration_sec: Optional[float] = None,
    buffer_sec: float = TTS_LEAD_IN_SEC + TTS_BREATH_TAIL_SEC,
    action_prompt: str = "",
) -> int:
    """Audio-first duration sizing: clamp measured TTS (or narration/dialogue word + pause estimate) to Omni's 3s-15s range."""
    if tts_duration_sec is not None and tts_duration_sec > 0:
        raw = math.ceil(tts_duration_sec + buffer_sec)
    else:
        spoken_narr = strip_vocal_markup_tags(narration_text or "")
        narr_words = len(re.findall(r"\S+", spoken_narr))
        tag_pause_sec = estimate_vocal_tag_pause_sec(narration_text or "")
        dialogue_lines = extract_character_dialogue_lines(action_prompt or "")
        dial_words = sum(len(re.findall(r"\S+", strip_vocal_markup_tags(ln))) for ln in dialogue_lines)
        if narr_words > 0 or dial_words > 0:
            est_narr = (narr_words / NARRATION_EST_WPS + tag_pause_sec + buffer_sec) if narr_words > 0 else 0.0
            turn_pause = 0.45 * max(0, len(dialogue_lines) - 1)
            est_dial = (dial_words / NARRATION_EST_WPS + turn_pause + 1.4) if dial_words > 0 else 0.0
            raw = math.ceil(max(est_narr, est_dial))
        else:
            raw = math.ceil(6.0 + buffer_sec)
    return max(MIN_CLIP_DURATION_SEC, min(MAX_CLIP_DURATION_SEC, int(raw)))


def evaluate_narration_fit(
    narration_text: str,
    *,
    duration_sec: int = 10,
    tts_duration_sec: Optional[float] = None,
    has_video: bool = False,
) -> dict[str, Any]:
    """Evaluate whether a scene's off-screen narration fits cleanly inside its video duration (and Omni's 15s ceiling)."""
    raw_clean = (narration_text or "").strip()
    spoken_clean = strip_vocal_markup_tags(raw_clean)
    words = len(re.findall(r"\S+", spoken_clean))
    tag_pause_sec = estimate_vocal_tag_pause_sec(raw_clean)
    clip_dur = max(MIN_CLIP_DURATION_SEC, min(MAX_CLIP_DURATION_SEC, int(duration_sec or 10)))
    if not spoken_clean:
        return {
            "status": "empty",
            "word_count": 0,
            "measured_sec": None,
            "estimated_sec": 0.0,
            "effective_audio_sec": 0.0,
            "clip_duration_sec": clip_dur,
            "effective_limit_sec": clip_dur if has_video else MAX_CLIP_DURATION_SEC,
            "max_spoken_sec": round(max(2.0, (clip_dur if has_video else MAX_CLIP_DURATION_SEC) - 0.6), 1),
            "recommended_clip_sec": clip_dur,
            "overflow_sec": 0.0,
            "exceeds_max_clip": False,
            "exceeds_rendered_clip": False,
            "max_recommended_words": max(5, int((clip_dur - 0.8) * NARRATION_EST_WPS)),
        }

    estimated_sec = round(words / NARRATION_EST_WPS + tag_pause_sec, 1)
    measured_sec = round(float(tts_duration_sec), 2) if (tts_duration_sec is not None and float(tts_duration_sec) > 0) else None
    effective_audio_sec = measured_sec if measured_sec is not None else estimated_sec
    effective_limit_sec = clip_dur if has_video else MAX_CLIP_DURATION_SEC
    max_spoken_sec = round(max(2.0, effective_limit_sec - 0.6), 1)
    overflow_sec = round(max(0.0, effective_audio_sec - max_spoken_sec), 2)
    exceeds_max_clip = bool(effective_audio_sec > MAX_SAFE_SPOKEN_SEC)
    exceeds_rendered_clip = bool(has_video and effective_audio_sec > (clip_dur - 0.45))
    recommended_clip_sec = compute_recommended_duration(raw_clean, tts_duration_sec=measured_sec)

    if exceeds_max_clip or exceeds_rendered_clip or overflow_sec > 0.0:
        status = "overflow"
    elif (max_spoken_sec - effective_audio_sec) <= 0.6:
        status = "tight"
    else:
        status = "fits"

    return {
        "status": status,
        "word_count": words,
        "measured_sec": measured_sec,
        "estimated_sec": estimated_sec,
        "effective_audio_sec": round(effective_audio_sec, 2),
        "clip_duration_sec": clip_dur,
        "effective_limit_sec": effective_limit_sec,
        "max_spoken_sec": max_spoken_sec,
        "recommended_clip_sec": recommended_clip_sec,
        "overflow_sec": overflow_sec,
        "exceeds_max_clip": exceeds_max_clip,
        "exceeds_rendered_clip": exceeds_rendered_clip,
        "max_recommended_words": max(5, int((effective_limit_sec - 0.8) * NARRATION_EST_WPS)),
    }


def sanitize_prompt_text(text: str) -> str:
    """Strip deprecated media tags and collapse extra whitespace."""
    cleaned = DEPRECATED_TAG_RE.sub("", text or "")
    return re.sub(r"\s+", " ", cleaned).strip()


def sanitize_multiline_prompt_text(text: str) -> str:
    """Strip deprecated media tags while preserving intentional line structure for shot plans."""
    cleaned = DEPRECATED_TAG_RE.sub("", text or "")
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in cleaned.splitlines()]
    return "\n".join(ln for ln in lines if ln).strip()


_TIMECODE_SPLIT_RE = re.compile(r"(\[\s*\d+\s*[-–]\s*\d+\s*s\s*\])", re.IGNORECASE)
_SHOT_HEADER_RE = re.compile(
    r"^(?:[-*]\s*)?(?:Shot\s+\d+\s*(?:\[\s*\d+\s*[-–]\s*\d+\s*s\s*\])?|(?:\[\s*\d+\s*[-–]\s*\d+\s*s\s*\]))\s*[:—-]?\s*",
    re.IGNORECASE,
)


def _extract_sequence_and_shots(
    raw_action: str,
    duration: int,
) -> tuple[str, list[str]]:
    """Parse structured or time-coded scene direction into SEQUENCE summary + EACH SHOT lines."""
    clean_multi = sanitize_multiline_prompt_text(raw_action)
    if not clean_multi:
        return (
            f"{duration}s clip organized as a single continuous take in continuous real time with no unintended cuts.",
            [
                f"Shot 1 [0-{duration}s]:\n"
                "  - Start frame: Establish the primary set and subjects cleanly in place before movement begins.\n"
                "  - Action: Execute smooth continuous physical motion from start to completion rather than static posing.\n"
                "  - Ends on: A clean visual settling beat holding the final composition."
            ],
        )

    # Normalize single-line "SEQUENCE: ... Shot 1 [0-5s]: ... Shot 2 [5-10s]: ..." onto distinct lines
    # so the SEQUENCE header never swallows inline Shot blocks!
    normalized_multi = re.sub(
        r"(?<!\n)\s+(?=(?:[-*]\s*)?Shot\s+\d+\b)",
        "\n",
        clean_multi,
        flags=re.IGNORECASE,
    )

    explicit_sequence = ""
    body_lines: list[str] = []
    for ln in normalized_multi.splitlines():
        if re.match(r"^(?:SEQUENCE|SHOT PLAN)\s*:\s*", ln, re.IGNORECASE):
            val = re.sub(r"^(?:SEQUENCE|SHOT PLAN)\s*:\s*", "", ln, flags=re.IGNORECASE).strip()
            if val:
                explicit_sequence = val
            continue
        if re.match(r"^(?:EACH SHOT|SHOTS)\s*:?\s*$", ln, re.IGNORECASE):
            continue
        body_lines.append(ln)

    body = "\n".join(body_lines).strip()
    has_structured_fields = bool(
        re.search(r"\bstart\s+frame\s*:", body, re.IGNORECASE)
        and re.search(r"\bends?\s+on\s*:", body, re.IGNORECASE)
    )

    shot_blocks: list[str] = []
    if has_structured_fields:
        # Preserve explicit Shot N / Start frame / Action / Ends on lines cleanly formatted
        current_lines: list[str] = []
        for ln in body.splitlines():
            if re.match(r"^(?:[-*]\s*)?Shot\s+\d+", ln, re.IGNORECASE):
                if current_lines:
                    shot_blocks.append("\n".join(current_lines))
                    current_lines = []
                # Split inline "Shot 1 [0-4s] — Start frame: ... Action: ... Ends on: ..." into neat sub-bullets
                inline_match = re.match(
                    r"^(?:[-*]\s*)?(Shot\s+\d+(?:\s*\[\s*\d+\s*[-–]\s*\d+\s*s\s*\])?)\s*[:—-]?\s*(.*)$",
                    ln,
                    re.IGNORECASE,
                )
                if inline_match and inline_match.group(2):
                    hdr = inline_match.group(1).strip()
                    rest = inline_match.group(2).strip()
                    parts = re.split(r"(?=(?:Start\s+frame|Action|Ends?\s+on)\s*:)", rest, flags=re.IGNORECASE)
                    current_lines.append(f"{hdr}:")
                    for p in parts:
                        p_clean = p.strip(" ;—-")
                        if p_clean:
                            current_lines.append(f"  - {p_clean}")
                else:
                    current_lines.append(ln.lstrip("-* ").rstrip(":") + ":")
            elif re.match(r"^(?:[-*]\s*)?(?:Start\s+frame|Action|Ends?\s+on)\s*:", ln, re.IGNORECASE):
                clean_sub = re.sub(r"^(?:[-*]\s*)", "", ln).strip()
                if not current_lines:
                    current_lines.append(f"Shot 1 [0-{duration}s]:")
                current_lines.append(f"  - {clean_sub}")
            else:
                if current_lines:
                    current_lines.append(f"  {ln}")
                else:
                    current_lines.append(f"Shot 1 [0-{duration}s]: {ln}")
        if current_lines:
            shot_blocks.append("\n".join(current_lines))
    else:
        flat = sanitize_prompt_text(body)
        tokens = _TIMECODE_SPLIT_RE.split(flat)
        if len(tokens) >= 3:
            beat_idx = 0
            i = 0
            while i < len(tokens):
                tok = tokens[i].strip()
                if _TIMECODE_SPLIT_RE.fullmatch(tok):
                    beat_idx += 1
                    beat_desc = tokens[i + 1].strip() if i + 1 < len(tokens) else ""
                    if beat_desc:
                        shot_blocks.append(f"Shot {beat_idx} {tok}: {beat_desc}")
                    i += 2
                else:
                    # Skip redundant leading reference/continuity preamble already placed in REFERENCES / SEQUENCE
                    is_ref_preamble = bool(
                        re.match(r"^(?:Image\s+1|Reference\s+binding|Single\s+continuous)", tok, re.IGNORECASE)
                    )
                    if tok and beat_idx == 0 and not is_ref_preamble:
                        beat_idx += 1
                        shot_blocks.append(f"Shot {beat_idx}: {tok}")
                    i += 1
        if not shot_blocks:
            shot_blocks.append(
                f"Shot 1 [0-{duration}s]:\n"
                f"  - Start frame: Establish the scene framing cleanly before physical action starts.\n"
                f"  - Action: {flat}\n"
                f"  - Ends on: Complete the physical motion cleanly on a clear closing visual beat."
            )

    if explicit_sequence:
        seq_summary = explicit_sequence if explicit_sequence.endswith(".") else f"{explicit_sequence}."
    else:
        has_explicit_cut = bool(
            re.search(r"\b(cut\s+to|one\s+cut|two\s+setups|setup\s+2|reverse\s+shot|cut\s+trigger)\b", body, re.IGNORECASE)
        )
        if has_explicit_cut and len(shot_blocks) > 1:
            seq_summary = (
                f"{duration}s clip organized into {len(shot_blocks)} setups in continuous real time; "
                "execute cuts only on the exact visual cues specified at the end of each shot."
            )
        elif len(shot_blocks) > 1:
            seq_summary = (
                f"{duration}s clip organized as a single continuous take across {len(shot_blocks)} sequential beats "
                "in continuous real time with no unintended cuts."
            )
        else:
            seq_summary = (
                f"{duration}s clip organized as a single continuous take in continuous real time with no unintended cuts."
            )

    return seq_summary, shot_blocks


_VOICE_STYLE_HINT_RE = re.compile(
    r"\b(narrator|storyteller|storytelling|voiceover|voice-over|vocal|spoken|cadence|speaking|accent|delivery|announcer|explainer|pauses)\b",
    re.IGNORECASE,
)


def _extract_non_vocal_audio_style(*candidates: str) -> str:
    """Return musical/ambient audio style for Omni video SOUND blocks, skipping narrator voice-delivery prompts."""
    for raw in candidates:
        cleaned = sanitize_prompt_text(raw or "").rstrip(".")
        if not cleaned:
            continue
        if _VOICE_STYLE_HINT_RE.search(cleaned):
            continue
        return cleaned
    return ""


_TEMPORAL_CUT_TERM_RE = re.compile(
    r"\b(?:cut\s+transitions?|jump\s+cuts?|eyeline\s+cuts?|eye-line\s+cuts?|hard\s+cuts?|quick\s+cuts?|"
    r"rhythmic\s+cuts?|clean\s+cuts?|snap\s+cuts?|scene\s+cuts?|editorial\s+cuts?|cuts|transitions?|dissolves?|montages?)\b",
    re.IGNORECASE,
)
_EXPLICIT_NO_CUT_RE = re.compile(r"\b(?:zero|no|without)\s+(?:unintended\s+)?(?:jump\s+)?(?:cuts?|transitions?)\b", re.IGNORECASE)


def sanitize_continuous_temporal_style(text: str) -> str:
    """Strip edit-cut/transition phrases from a Temporal Style prompt so single-take Omni clips never jump-cut."""
    cleaned = sanitize_prompt_text(text or "").rstrip(".")
    if not cleaned:
        return ""
    if not _TEMPORAL_CUT_TERM_RE.search(cleaned):
        return cleaned

    # Split into comma/semicolon clauses and drop clauses that ask for cuts or transitions
    # (while preserving explicit negative guards like "zero cuts" or "no jump cuts").
    raw_clauses = [c.strip() for c in re.split(r"[,;]+", cleaned) if c.strip()]
    kept: list[str] = []
    removed_any = False
    for clause in raw_clauses:
        if _TEMPORAL_CUT_TERM_RE.search(clause) and not _EXPLICIT_NO_CUT_RE.search(clause):
            # If the clause combines valid motion with "and ... cut transitions", preserve the valid prefix before "and/with"
            sub = re.split(r"\s+(?:and|with)\s+(?=[^,]*\b(?:cut|cuts|transitions?|dissolves?|montages?)\b)", clause, maxsplit=1, flags=re.IGNORECASE)
            if len(sub) == 2 and sub[0].strip() and not _TEMPORAL_CUT_TERM_RE.search(sub[0]):
                kept.append(sub[0].strip())
            removed_any = True
        else:
            kept.append(clause)

    result = ", ".join(kept).strip(" ,;-")
    result = re.sub(r"\s+(?:and|with)\s*$", "", result, flags=re.IGNORECASE).strip(" ,;-")
    if not result:
        return "Smooth unhurried continuous camera motion with rigid world-lock and a deliberate camera stopping cue"
    if removed_any and "continuous" not in result.lower() and "unbroken" not in result.lower():
        result = f"{result}, unfolding in one smooth unbroken continuous take"
    return result


def compile_temporal_style_video_prompt(
    temporal_prompt: str,
    *,
    duration_sec: int = 4,
    has_visual_reference_image: bool = False,
    visual_prompt: str = "",
    audio_prompt: str = "",
) -> str:
    """Compile a Step 2 Temporal Style preview video prompt using the strict 4-part structure."""
    clean_temporal = sanitize_continuous_temporal_style(temporal_prompt)
    clean_visual = sanitize_prompt_text(visual_prompt)
    clean_audio = _extract_non_vocal_audio_style(audio_prompt)

    ref_lines: list[str] = ["REFERENCES"]
    if has_visual_reference_image:
        ref_lines.append(
            "- Use the first image as the Master Style Key locking visual medium, texture, lighting, lens depth, "
            "and color palette without copying unrelated foreground objects."
        )
    elif clean_visual:
        ref_lines.append(f"- Visual style anchor (text-defined): {clean_visual}.")
    else:
        ref_lines.append("- Visual style anchor: Clean atmospheric cinematic showcase.")

    seq_lines = [
        "SEQUENCE",
        f"- {duration_sec}s single continuous unbroken take in real time with ZERO cuts, ZERO jump cuts, ZERO scene switches, and ZERO transitions, designed strictly as an in-shot temporal motion study.",
        f"- Temporal style (in-shot camera trajectory, cadence & pacing): {clean_temporal}.",
        "- Motion discipline & rigid world-lock: Separate camera movement from world stability so all architecture, furniture, and untouched resting props stay rigidly anchored in world space with natural parallax (zero sliding, warping, morphing, or abrupt cuts), ending on a deliberate camera stopping cue.",
    ]

    shot_lines = [
        "EACH SHOT",
        f"- Shot 1 [0-{duration_sec}s]:",
        "  - Start frame: Open on a single coherent atmospheric composition matching the visual style with steady baseline framing and all scenery and resting props firmly grounded in place.",
        f"  - Action: Execute one unbroken continuous camera move demonstrating this motion cadence and pacing rhythm: {clean_temporal}. Keep every stationary object rigidly anchored in world space with zero mid-clip cuts or camera resets.",
        "  - Ends on: The camera glides cleanly to its deliberate stopping cue and holds smoothly on the final settled composition.",
    ]

    sound_lines = [
        "SOUND",
        f"- Audio timeline (in the exact order heard): {clean_audio or 'Subtle atmospheric room tone and gentle environmental ambience synced to the camera motion, fading softly as the shot settles.'}",
        "- No spoken dialogue. No voiceover narration.",
    ]

    return "\n\n".join(
        [
            "\n".join(ref_lines),
            "\n".join(seq_lines),
            "\n".join(shot_lines),
            "\n".join(sound_lines),
        ]
    )


def compile_character_reel_video_prompt(
    project: dict[str, Any],
    asset: dict[str, Any],
    *,
    duration_sec: int = 3,
    has_style_reference_image: bool = False,
    has_portrait_image: bool = False,
) -> str:
    """Compile a strict 4-part, zero-jump-cut 3s-5s Living Character Reference Video prompt for Gemini Omni."""
    dur = max(3, min(5, int(duration_sec or 3)))
    name = sanitize_prompt_text(asset.get("name") or "Character")
    desc = sanitize_prompt_text(asset.get("description") or asset.get("visual_prompt") or "")[:300]
    cprof = asset.get("character_profile") if isinstance(asset.get("character_profile"), dict) else {}
    acting_style = sanitize_prompt_text(cprof.get("acting_style") or "").rstrip(".")
    style_cfg = project.get("style_config") if isinstance(project.get("style_config"), dict) else {}
    vis_cfg = style_cfg.get("visual") if isinstance(style_cfg.get("visual"), dict) else {}
    vis_prompt = sanitize_prompt_text(
        vis_cfg.get("prompt") or (project.get("style_guide") or {}).get("visual_style") or ""
    )[:260]

    ref_lines: list[str] = ["REFERENCES"]
    bindings: list[str] = []
    if has_style_reference_image and has_portrait_image:
        bindings.append("the first image as the Master Style Key locking rendering medium, lighting, texture, and palette")
        bindings.append(
            f"the second image for character {name} — locks exact face, hair, proportions, and costume ({desc})"
        )
    elif has_portrait_image:
        bindings.append(
            f"the first image for character {name} — locks exact face, hair, proportions, and costume ({desc})"
        )
    elif has_style_reference_image:
        bindings.append("the first image as the Master Style Key locking rendering medium, lighting, and palette")

    if bindings:
        ref_lines.append("- Image reference binding: Use " + "; ".join(bindings) + ".")
    if vis_prompt and not has_style_reference_image:
        ref_lines.append(f"- Visual style direction: {vis_prompt}.")

    seq_lines = [
        "SEQUENCE",
        f"- {dur}s single continuous unbroken character showcase take in real time with ZERO cuts, ZERO jump cuts, and ZERO camera resets.",
        "- Locked-off static medium close-up studio camera at eye level so all motion belongs purely to the character's subtle head turn, gaze, blinking, and calm breathing.",
        "- Rigid world-lock: the clean studio backdrop, lighting, and costume geometry remain 100% stable with zero morphing, zero extra people, and zero on-screen text.",
    ]

    shot_lines = [
        "EACH SHOT",
    ]
    if acting_style:
        shot_lines.append(
            f"- Character acting & physicality ({name}): {acting_style} — express this posture, gaze rhythm, and micro-mannerism naturally inside the showcase turn."
        )
    shot_lines.extend(
        [
            f"- Shot 1 [0-{dur}s]:",
            f"  - Start frame: Centered medium close-up of {name} standing calmly against an uncluttered neutral backdrop matching the Master Style Key, facing gently forward with authentic posture.",
            (
                f"  - Action: {name} blinks naturally, turns their head smoothly from a slight left 3/4 angle across center to a slight right 3/4 angle showing authentic facial features, hair movement, and subtle physicality matching how {name} acts ({acting_style}) while keeping studio background steady."
                if acting_style
                else f"  - Action: {name} blinks naturally, turns their head smoothly from a slight left 3/4 angle across center to a slight right 3/4 angle showing authentic facial features, hair movement, and subtle warmth in expression while keeping torso and studio background steady."
            ),
            f"  - Ends on: {name} settles smoothly back toward center eye-level gaze holding calmly on the final frame.",
        ]
    )

    sound_lines = [
        "SOUND",
        "- Audio timeline (in the exact order heard): Quiet studio room tone and subtle fabric rustle only.",
        "- No spoken dialogue. No voiceover narration.",
    ]

    return "\n\n".join(
        [
            "\n".join(ref_lines),
            "\n".join(seq_lines),
            "\n".join(shot_lines),
            "\n".join(sound_lines),
        ]
    )


def resolve_scene_audio_mode(scene: dict[str, Any], *, has_char_dialogue: Optional[bool] = None) -> str:
    """Resolve a scene's effective audio mode: 'dialogue' | 'narration' | 'music_action' | 'ambient_only'."""
    raw = str(scene.get("audio_mode") or "auto").strip().lower()
    if raw in ("dialogue", "narration", "music_action", "ambient_only"):
        return raw
    if (scene.get("narration_text") or "").strip():
        return "narration"
    if has_char_dialogue is None:
        has_char_dialogue = _scene_has_character_dialogue(scene.get("action_prompt") or "")
    if has_char_dialogue:
        return "dialogue"
    return "music_action"


_EXTERNAL_SCORE_MUSIC_NOUNS = (
    r"(?:lute|cello|violin|viola|strings?|harpsichord|piano|harp|flute|brass|horn|oboe|guitar|chimes?|celesta|"
    r"synth(?:esizer)?|orchestra(?:l)?|symphon(?:y|ic)|melody|melodies|score|soundtrack|underscore|music(?:al)?|"
    r"chord|note|drum\s*beat|percussion|bassline|arpeggio)"
)
_TRAILING_MUSIC_PHRASE_RE = re.compile(
    rf"(?:,?\s*(?:and\s+)?)?\b(?:beneath|under|over|with|accompanied\s+by|layered\s+with|fading\s+into|swelling\s+into|backed\s+by)\b"
    rf"[^.,;\n]{{0,70}}\b{_EXTERNAL_SCORE_MUSIC_NOUNS}\b[^.,;\n]{{0,30}}",
    re.IGNORECASE,
)
_CLAUSE_MUSIC_PHRASE_RE = re.compile(
    rf"\b{_EXTERNAL_SCORE_MUSIC_NOUNS}\b",
    re.IGNORECASE,
)


def _strip_music_cues_for_external_score(audio_text: str) -> str:
    """Remove non-diegetic musical score/instrument phrases from Omni Bus 1 `audio_prompt` when Step 5 overlays Bus 3 Lyria."""
    if not audio_text:
        return ""
    cleaned = _TRAILING_MUSIC_PHRASE_RE.sub("", audio_text)
    # Also filter standalone comma/semicolon-separated clauses that purely describe musical instruments/score
    segments = [seg.strip() for seg in re.split(r"[;]", cleaned) if seg.strip()]
    kept_segments: list[str] = []
    for seg in segments:
        clauses = [c.strip() for c in seg.split(",") if c.strip()]
        kept_clauses = [
            c
            for c in clauses
            if not (
                _CLAUSE_MUSIC_PHRASE_RE.search(c)
                and not re.search(
                    r"\b(?:voice|voices|whisper|dialogue|speech|footsteps?|rain|wind|thunder|hooves|crackle|rustle|murmur|silence|hush|breathe?|sigh|gasp|clink|folding|breeze)\b",
                    c,
                    re.IGNORECASE,
                )
            )
        ]
        if kept_clauses:
            joined = ", ".join(kept_clauses)
            joined = re.sub(r",?\s*\band\s*$", "", joined, flags=re.IGNORECASE).strip(" ,;.")
            if joined:
                kept_segments.append(joined)
    result = "; ".join(kept_segments).strip(" ,;.")
    result = re.sub(r"\s{2,}", " ", result)
    return result or "Subtle environment ambience and tactile diegetic foley cues ordered with the visual beats"


def compile_scene_prompt(
    project: dict[str, Any],
    scene: dict[str, Any],
    style_key_asset: Optional[dict[str, Any]],
    scene_assets: list[dict[str, Any]],
    active_rules: list[dict[str, Any]],
    *,
    previous_scene: Optional[dict[str, Any]] = None,
) -> CompiledScenePrompt:
    """Compile an Omni 1.2 Flash video prompt strictly in the 4-part REFERENCES / SEQUENCE / EACH SHOT / SOUND structure."""
    warnings: list[str] = []
    ordered_assets: list[dict[str, Any]] = []

    if style_key_asset:
        ordered_assets.append(style_key_asset)
    else:
        warnings.append("Master Style Key is missing; visual cohesion may drift.")

    max_scene_assets = MAX_OMNI_REFERENCE_IMAGES - len(ordered_assets)
    unique_scene_assets: list[dict[str, Any]] = []
    seen_ids = {style_key_asset["id"]} if style_key_asset else set()
    for asset in scene_assets:
        if asset["id"] in seen_ids:
            continue
        seen_ids.add(asset["id"])
        unique_scene_assets.append(asset)

    if len(unique_scene_assets) > max_scene_assets:
        warnings.append(
            f"Scene referenced {len(unique_scene_assets)} assets; capped to {max_scene_assets} "
            f"to respect Gemini Omni 1.2 Flash's {MAX_OMNI_REFERENCE_IMAGES}-image limit."
        )
        unique_scene_assets = unique_scene_assets[:max_scene_assets]

    ordered_assets.extend(unique_scene_assets)

    ordered_asset_ids: list[str] = []
    ordered_media_ids: list[str] = []
    binding_clauses: list[str] = []

    # Build ordered image slots (respecting Omni's 6-image limit).
    # Characters with BOTH Portrait + Full Body bind both images whenever spare slots remain!
    spare_slots = max(0, MAX_OMNI_REFERENCE_IMAGES - len(ordered_assets))
    slot_entries: list[tuple[Optional[str], str]] = []

    for asset in ordered_assets:
        ordered_asset_ids.append(asset["id"])
        kind = asset.get("kind", "asset")
        desc = sanitize_rai_visual_hazards(sanitize_prompt_text(asset.get("description", "")))[:140]

        if kind == "character":
            cprof = asset.get("character_profile") if isinstance(asset.get("character_profile"), dict) else {}
            portrait_mid = cprof.get("portrait_media_id") or asset.get("media_id")
            full_body_mid = cprof.get("full_body_media_id")
            has_both = bool(portrait_mid and full_body_mid and full_body_mid != portrait_mid)

            if has_both and spare_slots > 0:
                spare_slots -= 1
                slot_entries.append(
                    (
                        portrait_mid,
                        f"for character {asset['name']} (Portrait) — locks exact face, eyes, hair, and facial expression ({desc})",
                    )
                )
                slot_entries.append(
                    (
                        full_body_mid,
                        f"for character {asset['name']} (Full Body) — locks head-to-toe silhouette, proportions, complete wardrobe, and footwear",
                    )
                )
            elif full_body_mid:
                slot_entries.append(
                    (
                        full_body_mid,
                        f"for character {asset['name']} (Full Body) — locks face, proportions, and complete wardrobe ({desc})",
                    )
                )
            else:
                if not portrait_mid:
                    warnings.append(f"Asset '{asset['name']}' has no generated image yet.")
                slot_entries.append(
                    (
                        portrait_mid,
                        f"for character {asset['name']} — locks face, proportions, and costume ({desc})",
                    )
                )
        elif kind == "style_key":
            mid = asset.get("media_id")
            if not mid:
                warnings.append(f"Asset '{asset['name']}' has no generated image yet.")
            slot_entries.append(
                (
                    mid,
                    "as the Master Style Key locking texture, lighting, lens depth, and color palette",
                )
            )
        elif kind == "location":
            mid = asset.get("media_id")
            if not mid:
                warnings.append(f"Asset '{asset['name']}' has no generated image yet.")
            slot_entries.append(
                (
                    mid,
                    f"for location {asset['name']} — establishes where the camera stands and what is visible in the set ({desc})",
                )
            )
        else:
            mid = asset.get("media_id")
            if not mid:
                warnings.append(f"Asset '{asset['name']}' has no generated image yet.")
            slot_entries.append(
                (
                    mid,
                    f"for hero prop {asset['name']} — locks exact object design, scale, and material ({desc})",
                )
            )

    for idx, (mid, clause_body) in enumerate(slot_entries[:MAX_OMNI_REFERENCE_IMAGES]):
        if mid:
            ordered_media_ids.append(mid)
        ordinal = ORDINALS[idx] if idx < len(ORDINALS) else f"#{idx + 1}"
        binding_clauses.append(f"the {ordinal} image {clause_body}")

    duration = int(scene.get("duration_sec") or 10)
    style_guide = project.get("style_guide") or {}
    raw_cfg = project.get("style_config")
    style_setup = (
        raw_cfg
        if isinstance(raw_cfg, dict) and raw_cfg
        else (style_guide.get("style_setup") if isinstance(style_guide.get("style_setup"), dict) else {})
    )
    vis_setup = style_setup.get("visual") if isinstance(style_setup.get("visual"), dict) else {}
    tmp_setup = style_setup.get("temporal") if isinstance(style_setup.get("temporal"), dict) else {}

    # ==================== 1. REFERENCES ====================
    ref_section: list[str] = ["REFERENCES"]
    if binding_clauses:
        ref_section.append(
            "- Image reference binding (every reference has one explicit job): Use "
            + "; ".join(binding_clauses)
            + ". Use all provided images strictly as style, spatial, character, and prop references rather than literal starting frames."
        )

    # Natural-language video reference binding (Visual Style, Temporal Style, and Character Reference Videos)
    max_ref_vids = MAX_OMNI_REFERENCE_VIDEOS_LONG if duration > 10 else MAX_OMNI_REFERENCE_VIDEOS_SHORT
    video_ref_entries: list[tuple[str, str]] = []
    vis_is_video = vis_setup.get("media_kind") == "video" or vis_setup.get("source_type") == "video"
    vis_video_id = vis_setup.get("media_id") if vis_is_video else None
    tmp_use_vid = tmp_setup.get("use_video_reference", True)
    tmp_is_video = tmp_setup.get("media_kind") == "video" or (tmp_use_vid and bool(tmp_setup.get("media_id")))
    tmp_video_id = tmp_setup.get("media_id") if (tmp_is_video and tmp_use_vid) else None

    if vis_video_id and tmp_video_id and (tmp_setup.get("shared_with_visual") or vis_video_id == tmp_video_id):
        video_ref_entries.append(
            (
                vis_video_id,
                "to lock both visual style (texture, color palette, lighting) and temporal style (camera motion, animation cadence, pacing) without copying its specific subjects",
            )
        )
    elif vis_video_id and tmp_video_id:
        if max_ref_vids >= 2:
            video_ref_entries.append(
                (
                    vis_video_id,
                    "for visual style (texture, color palette, lighting) without copying its subjects",
                )
            )
            video_ref_entries.append(
                (
                    tmp_video_id,
                    "strictly for temporal style (camera movement, motion cadence, pacing, and rhythm) without copying its subjects",
                )
            )
        else:
            video_ref_entries.append(
                (
                    tmp_video_id,
                    "strictly for temporal style (camera movement, motion cadence, pacing, and rhythm) without copying its subjects",
                )
            )
            warnings.append(
                f"Clip duration is {duration}s (Gemini Omni 1.2 Flash supports at most 1 reference video for 11s-15s clips); "
                "using Visual Style keyframe image alongside the Temporal Style reference video."
            )
    elif vis_video_id:
        video_ref_entries.append(
            (
                vis_video_id,
                "for visual style (texture, color palette, lighting) without copying its subjects",
            )
        )
    elif tmp_video_id:
        video_ref_entries.append(
            (
                tmp_video_id,
                "strictly for temporal style (camera movement, motion cadence, pacing, and rhythm) without copying its subjects",
            )
        )

    # Attach Character Reference Videos (3s living character personas) within Omni's ref-video slot cap
    seen_vid_ids = {vid for vid, _ in video_ref_entries}
    for asset in unique_scene_assets:
        if asset.get("kind") != "character":
            continue
        cprof = asset.get("character_profile") if isinstance(asset.get("character_profile"), dict) else {}
        char_vid_id = cprof.get("character_video_media_id")
        if not char_vid_id or not cprof.get("use_video_reference", True) or char_vid_id in seen_vid_ids:
            continue
        if len(video_ref_entries) >= max_ref_vids:
            warnings.append(
                f"Character '{asset['name']}' 3s video reference deferred on {duration}s clip "
                f"(Omni limit: {max_ref_vids} ref video(s)); portrait image reference remains active."
            )
            continue
        seen_vid_ids.add(char_vid_id)
        video_ref_entries.append(
            (
                char_vid_id,
                f"for character {asset['name']} — locks 3D facial likeness, hair, expression, and natural movement across angles without copying its studio backdrop",
            )
        )

    ordered_video_media_ids = [vid for vid, _ in video_ref_entries]
    video_binding_clauses: list[str] = []
    for v_idx, (_vid, job_desc) in enumerate(video_ref_entries):
        if len(video_ref_entries) == 1:
            video_binding_clauses.append(f"the reference video {job_desc}")
        else:
            ord_lbl = ORDINALS[v_idx] if v_idx < len(ORDINALS) else f"#{v_idx + 1}"
            video_binding_clauses.append(f"the {ord_lbl} reference video {job_desc}")

    if video_binding_clauses:
        ref_section.append("- Video reference binding: Use " + "; ".join(video_binding_clauses) + ".")

    # Hybrid Audio Architecture:
    # - On-screen character dialogue ALWAYS lives inside Omni's video prompt for lip-sync & breath timing,
    #   using plain-English acoustic voice profiles in REFERENCES (never Flow UI `@Voice` tags).
    # - Off-screen narrator voiceover defaults to "separate_tts" (locked Gemini 3.8 Flash TTS with per-scene emotion control
    #   mixed cleanly over ducked Omni SFX in Step 5), or optionally "native_omni" if the user toggles native Omni VO.
    raw_action_orig = sanitize_rai_visual_hazards(scene.get("action_prompt") or scene.get("beat_summary") or "")
    warnings.extend(lint_scene_rai_risks(project, scene, unique_scene_assets))
    narration_text = sanitize_prompt_text(scene.get("narration_text") or "")
    audio_setup = style_setup.get("audio") if isinstance(style_setup.get("audio"), dict) else {}
    narration_mode = str(audio_setup.get("narration_mode") or "separate_tts").strip()
    if narration_mode not in ("separate_tts", "native_omni"):
        narration_mode = "separate_tts"

    char_voice_entries: list[tuple[str, str, str]] = []
    for asset in unique_scene_assets:
        if asset.get("kind") != "character":
            continue
        cprof = asset.get("character_profile") if isinstance(asset.get("character_profile"), dict) else {}
        base_v = str(cprof.get("base_voice") or "").strip()
        v_name = sanitize_prompt_text(cprof.get("voice_name") or "")
        if not v_name and base_v:
            v_name = f"{sanitize_prompt_text(asset.get('name') or 'Character')} {base_v}"
        if v_name:
            v_desc = _describe_voice_acoustics(base_v, str(cprof.get("performance_style") or ""))
            char_voice_entries.append((sanitize_prompt_text(asset.get("name") or "Character"), v_name, v_desc))

    has_char_dialogue = _scene_has_character_dialogue(raw_action_orig, [vn for _, vn, _ in char_voice_entries])
    raw_action = _strip_legacy_at_voice_tokens(raw_action_orig)
    effective_audio_mode = resolve_scene_audio_mode(scene, has_char_dialogue=has_char_dialogue)
    if effective_audio_mode in ("music_action", "ambient_only"):
        has_char_dialogue = False

    if effective_audio_mode == "narration":
        narration_fit = evaluate_narration_fit(
            narration_text,
            duration_sec=duration,
            tts_duration_sec=scene.get("tts_duration_sec"),
            has_video=bool(scene.get("video_media_id")),
        )
        if narration_fit["status"] == "overflow":
            warnings.append(
                f"Narration audio ({narration_fit['effective_audio_sec']}s) exceeds "
                f"{'rendered ' if narration_fit['exceeds_rendered_clip'] else 'max '}"
                f"{narration_fit['effective_limit_sec']}s clip window by ~{narration_fit['overflow_sec']}s — "
                f"tighten to ~{narration_fit['max_recommended_words']} words."
            )

    embed_narration_in_omni = (
        bool(narration_text)
        and narration_mode == "native_omni"
        and effective_audio_mode not in ("music_action", "ambient_only")
    )

    if (
        effective_audio_mode not in ("music_action", "ambient_only")
        and has_char_dialogue
        and narration_text
        and narration_mode == "separate_tts"
    ):
        warnings.append(
            "This scene has both on-screen character dialogue and off-screen narration — clear off-screen narration so the narrator does not talk over the speaking character."
        )

    if has_char_dialogue and char_voice_entries:
        v_clauses = [f"{c_name} speaks with a {v_desc} voice" for c_name, _v_name, v_desc in char_voice_entries]
        ref_section.append("- Character voice references: " + "; ".join(v_clauses) + ".")

    narrator_voice = (
        str(audio_setup.get("voice") or project.get("narrator_voice") or style_guide.get("suggested_narrator_voice") or "Charon").strip()
    )
    scene_delivery = sanitize_prompt_text(str(scene.get("narration_delivery") or "")).rstrip(".")
    narrator_delivery = scene_delivery or sanitize_prompt_text(
        str(audio_setup.get("prompt") or project.get("narrator_style") or style_guide.get("narrator_tone") or "")
    ).rstrip(".")
    narrator_acoustics = _describe_voice_acoustics(narrator_voice, narrator_delivery)
    if embed_narration_in_omni:
        ref_section.append(
            f"- Off-screen narrator voice reference (VOICE ONLY — NEVER ON SCREEN): Speak strictly as a disembodied "
            f"voiceover overlay in a {narrator_acoustics} voice; "
            "NEVER depict a narrator, storyteller host, talking head, or extra figure in the video frame."
        )

    vis_is_uploaded_media = vis_setup.get("source_type") in ("image", "video") and bool(vis_setup.get("media_id"))
    vis_analysis = vis_setup.get("analysis") if isinstance(vis_setup.get("analysis"), dict) else {}
    vis_dna = sanitize_prompt_text(vis_analysis.get("style_summary", "")).rstrip(".")
    medium = sanitize_prompt_text(vis_setup.get("prompt", "") or style_guide.get("visual_style", ""))
    palette = sanitize_prompt_text(style_guide.get("color_palette", ""))
    camera = sanitize_continuous_temporal_style(style_guide.get("camera_language", ""))
    if vis_is_uploaded_media and vis_dna:
        ref_section.append(f"- Extracted visual style DNA: {vis_dna}.")
    elif not vis_is_uploaded_media and (medium or palette or camera):
        guide_bits = [b.rstrip(".") for b in (medium, palette, camera) if b]
        ref_section.append("- Visual direction: " + ". ".join(guide_bits) + ".")

    # ==================== 2. SEQUENCE ====================
    seq_summary, shot_blocks = _extract_sequence_and_shots(raw_action, duration)
    raw_temporal_dir = tmp_setup.get("prompt", "") or style_guide.get("temporal_style", "")
    is_single_take = "no unintended cuts" in seq_summary.lower() or "single continuous" in seq_summary.lower()
    temporal_dir = (
        sanitize_continuous_temporal_style(raw_temporal_dir)
        if is_single_take
        else sanitize_prompt_text(raw_temporal_dir)
    ).rstrip(".")
    tmp_analysis = tmp_setup.get("analysis") if isinstance(tmp_setup.get("analysis"), dict) else {}
    tmp_dna = sanitize_prompt_text(tmp_analysis.get("motion_summary", "")).rstrip(".")
    playbook_dir = sanitize_prompt_text(get_playbook_compiler_directive(project.get("pacing_template", ""))).rstrip(".")

    seq_section: list[str] = [
        "SEQUENCE",
        f"- Shot plan: {seq_summary}",
    ]
    if temporal_dir:
        seq_section.append(f"- Temporal style (motion, camera & pacing): {temporal_dir}.")
    if tmp_dna:
        seq_section.append(f"- Extracted temporal motion DNA: {tmp_dna}.")
    if playbook_dir:
        seq_section.append(f"- Playbook direction: {playbook_dir}.")
    if previous_scene:
        prev_qa = previous_scene.get("qa_report") if isinstance(previous_scene.get("qa_report"), dict) else {}
        prev_end = sanitize_prompt_text(prev_qa.get("observed_end_state", "")).rstrip(".")
        if prev_end:
            seq_section.append(f"- Continuity handoff from Scene {previous_scene.get('scene_index', '?')}: {prev_end}.")
    seq_section.append(
        "- Motion discipline & rigid world-lock: One dominant physical action per shot; separate camera movement from "
        "world stability so all architecture, furniture, and untouched resting props stay rigidly anchored in world space "
        "with natural parallax (zero sliding, floating, or unmotivated prop drift when a character approaches or the camera moves). "
        "Every object movement must have a visible physical cause (character hand/foot contact or named force like wind), "
        "keep camera simpler than complex body/hand motion, and obey each camera stopping cue."
    )

    # ==================== 3. EACH SHOT ====================
    shot_section: list[str] = ["EACH SHOT"]
    acting_entries: list[tuple[str, str]] = []
    for asset in unique_scene_assets:
        if asset.get("kind") != "character":
            continue
        cprof = asset.get("character_profile") if isinstance(asset.get("character_profile"), dict) else {}
        acting_text = sanitize_prompt_text(cprof.get("acting_style") or "").rstrip(".")
        if acting_text:
            acting_entries.append((sanitize_prompt_text(asset.get("name") or "Character"), acting_text))
    for char_name, acting_text in acting_entries:
        shot_section.append(
            f"- Character acting & physicality ({char_name}): {acting_text} — shape {char_name}'s posture, footsteps, gestures, and reactions in the shots below accordingly."
        )
    if len(acting_entries) >= 2:
        names_str = ", ".join(n for n, _ in acting_entries)
        shot_section.append(
            f"- Multi-character physical contrast: Keep {names_str} physically distinct in posture, movement tempo, and gesture scale so they never animate as synchronized clones."
        )
    if not any("Start frame:" in b for b in shot_blocks):
        shot_section.append(
            "- For every beat below: establish what is already in frame at the start, animate concrete step-by-step "
            "physical actions in order (never static posing), and end cleanly on the exact closing visual cue."
        )
    for blk in shot_blocks:
        shot_section.append(blk)

    if embed_narration_in_omni:
        omni_narr_text = strip_vocal_markup_tags(narration_text)
        shot_section.append(
            "- Off-screen narrator voiceover overlay (VOICE ONLY — narrator NEVER appears on screen; keep on-screen "
            f'characters\' mouths closed unless speaking their own explicit dialogue): Spoken over the visuals in a '
            f'{narrator_acoustics} voice: "{omni_narr_text}"'
        )

    on_screen = sanitize_prompt_text(scene.get("on_screen_text") or "")
    if on_screen:
        shot_section.append(
            f'- On-screen title text: Render crisp, legible tactile lettering matching the Style Key that reads verbatim: "{on_screen}".'
        )

    # ==================== 4. SOUND ====================
    # Keep non-vocal score/ambience separate from narrator vocal-delivery direction.
    music_setup = style_setup.get("music") if isinstance(style_setup.get("music"), dict) else {}
    scene_music_src = (scene.get("music_source") or "film_score").strip()
    has_external_music_track = (
        effective_audio_mode != "ambient_only"
        and scene_music_src != "none"
        and (
            (scene_music_src == "scene_cue" and bool(scene.get("music_media_id")))
            or (bool(music_setup.get("enabled", True)) and bool(music_setup.get("media_id")))
        )
    )

    global_audio_style = _extract_non_vocal_audio_style(
        audio_setup.get("prompt", ""),
        audio_setup.get("soundscape_hint", ""),
        style_guide.get("audio_style", ""),
    )
    audio_text = sanitize_prompt_text(
        scene.get("audio_prompt") or "Subtle environment ambience and tactile foley cues ordered with the visual beats."
    ).rstrip(".")
    if has_external_music_track:
        audio_text = _strip_music_cues_for_external_score(audio_text)

    sound_section: list[str] = [
        "SOUND",
        f"- Audio timeline (in the exact order heard): {audio_text}.",
    ]
    if has_external_music_track:
        sound_section.append(
            "- External Lyria soundtrack separation (CRITICAL — ZERO VIDEO MUSIC): An independent studio Lyria music "
            "score is overlaid continuously across the stitched film in Step 5 post-production. Render ONLY crisp "
            "diegetic physical foley, natural room ambience, and any scripted on-screen character dialogue — DO NOT "
            "generate background music, instruments, melodies, orchestral score, or synth soundtrack inside this clip."
        )
    elif global_audio_style:
        sound_section.append(f"- Overall audio & music style: {global_audio_style}.")

    if effective_audio_mode == "music_action":
        sound_section.append(
            "- Music + Action beat (ZERO SPEECH): No spoken dialogue. No voiceover narration. Keep all characters' "
            "mouths closed; emphasize crisp, punchy diegetic physical foley (footsteps, cloth rustle, "
            "props, impacts, weather) cleanly timed to the visual choreography so the Lyria music overlay shines in the foreground."
        )
    elif effective_audio_mode == "ambient_only":
        sound_section.append(
            "- Quiet ambient beat (ZERO SPEECH, ZERO SCORE): Natural room tone and subtle diegetic physical foley only. "
            "No spoken dialogue. No voiceover narration. No background musical score."
        )
    elif has_char_dialogue or embed_narration_in_omni:
        voice_mix_parts: list[str] = []
        if has_char_dialogue:
            voice_mix_parts.append(
                "Every speaking character delivers their quoted lines aloud on screen matching their acoustic voice profile "
                "with crisp, natural lip-sync, jaw/breath articulation, distinct vocal timbre, clean turn-taking "
                "(brief pause between speakers, silent reactive listener), zero voice swapping, and natural room acoustics."
            )
        if embed_narration_in_omni:
            voice_mix_parts.append(
                f"Off-screen narration overlay speaks cleanly in a {narrator_acoustics} voice "
                "strictly as disembodied voiceover (never showing a narrator visually)."
            )
        elif narration_text:
            voice_mix_parts.append(
                "No off-screen narrator voiceover in the video track (the locked studio narrator voiceover is mixed separately in post-production)."
            )
        voice_mix_parts.append(
            "Gently duck diegetic foley beneath spoken lines; zero unintended background chatter or gibberish."
            if has_external_music_track
            else "Gently duck diegetic foley and non-vocal music beneath spoken lines; zero unintended background chatter or gibberish."
        )
        sound_section.append("- Voice & dialogue mix: " + " ".join(voice_mix_parts))
    else:
        sound_section.append(
            "- Sound timing & clean voice bed: Place each foley or ambient cue next to the matching visual beat and leave quiet pauses where emotional reactions land. No spoken dialogue. No voiceover narration."
        )

    enabled_rules = [r for r in active_rules if r.get("enabled", True)]
    if has_char_dialogue or embed_narration_in_omni:
        # Filter out legacy speech-prohibiting guardrails so they never contradict explicit character dialogue or native narration overlays
        enabled_rules = [
            r
            for r in enabled_rules
            if "no spoken dialogue" not in str(r.get("rule_instruction") or "").lower()
            and "no voiceover narration" not in str(r.get("rule_instruction") or "").lower()
        ]
    if enabled_rules:
        guardrail_lines = [sanitize_prompt_text(r["rule_instruction"]) for r in enabled_rules[:14]]
        sound_section.append("- Production guardrails: " + " | ".join(guardrail_lines))

    compiled = "\n\n".join(
        [
            "\n".join(ref_section),
            "\n".join(seq_section),
            "\n".join(shot_section),
            "\n".join(sound_section),
        ]
    )
    return CompiledScenePrompt(
        compiled_prompt=compiled,
        ordered_asset_ids=ordered_asset_ids,
        ordered_media_ids=ordered_media_ids,
        applied_rule_count=len(enabled_rules),
        warnings=warnings,
        ordered_video_media_ids=ordered_video_media_ids,
    )
