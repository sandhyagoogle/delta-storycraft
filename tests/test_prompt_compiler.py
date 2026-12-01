"""Unit tests for the Failure-Rule Prompt Compiler and Audio-First Duration Sizing."""

from app.services.prompt_compiler import (
    compile_scene_prompt,
    compute_recommended_duration,
    sanitize_prompt_text,
)


def test_audio_first_duration_clamping():
    assert compute_recommended_duration("Short.", tts_duration_sec=1.2) == 3
    assert compute_recommended_duration("Medium line.", tts_duration_sec=6.4) == 8
    assert compute_recommended_duration("Very long monologue.", tts_duration_sec=18.0) == 15
    # Word-count estimate fallback when TTS not yet generated
    est = compute_recommended_duration(" ".join(["word"] * 22), tts_duration_sec=None)
    assert est == 11


def test_deprecated_tags_stripped():
    cleaned = sanitize_prompt_text("Use <FIRST_FRAME> and <IMAGE_REF_1> [# Sources: x] to animate Arthur.")
    assert "<FIRST_FRAME>" not in cleaned
    assert "<IMAGE_REF_1>" not in cleaned
    assert "[# Sources" not in cleaned
    assert "animate Arthur." in cleaned


def test_compile_enforces_six_image_cap_and_natural_language_binding():
    project = {
        "style_bible": {
            "visual_style": "Wool felt stop-motion diorama",
            "color_palette": "Royal blue and warm gold",
            "camera_language": "35mm macro dolly",
        }
    }
    style_key = {
        "id": "sk-1",
        "kind": "style_key",
        "name": "Master Style Key",
        "description": "Wool felt look",
        "media_id": "m-sk",
    }
    # Supply 7 scene assets — compiler must cap to 5 (+1 style key = 6 total)
    many_assets = [
        {
            "id": f"a-{i}",
            "kind": "character" if i < 4 else "prop",
            "name": f"Asset {i}",
            "description": f"Concrete description {i}",
            "media_id": f"m-{i}",
        }
        for i in range(7)
    ]
    scene = {
        "duration_sec": 10,
        "action_prompt": "[0-4s] Arthur grips hilt firmly. [4-10s] Pulls sword smoothly upward from stone.",
        "on_screen_text": "France, 1782",
        "audio_prompt": "Crackling embers and distant chimes",
    }
    rules = [
        {"enabled": True, "rule_instruction": "Avoid Santa Claus clichés."},
        {"enabled": False, "rule_instruction": "Disabled rule must not appear."},
    ]

    result = compile_scene_prompt(project, scene, style_key, many_assets, rules)

    assert len(result.ordered_asset_ids) == 6
    assert len(result.ordered_media_ids) == 6
    assert result.ordered_asset_ids[0] == "sk-1"
    assert any("capped to 5" in w for w in result.warnings)
    assert "the first image as the Master Style Key" in result.compiled_prompt
    assert "the second image for character Asset 0" in result.compiled_prompt
    assert "No spoken dialogue. No voiceover narration." in result.compiled_prompt
    assert '"France, 1782"' in result.compiled_prompt
    assert "Avoid Santa Claus clichés." in result.compiled_prompt
    assert "Disabled rule must not appear." not in result.compiled_prompt
    assert result.applied_rule_count == 1


def test_compile_handles_shared_and_separate_style_reference_videos():
    style_key = {
        "id": "sk-1",
        "kind": "style_key",
        "name": "Visual Style Key",
        "description": "Keyframe",
        "media_id": "m-kf",
    }
    scene_short = {
        "duration_sec": 8,
        "action_prompt": "[0-4s] Character walks forward. [4-8s] Character lifts lantern.",
        "on_screen_text": "",
        "audio_prompt": "Soft wind",
    }

    # 1. Shared reference video for both Visual & Temporal style
    proj_shared = {
        "style_bible": {"visual_style": "Gouache storybook"},
        "style_config": {
            "visual": {"source_type": "video", "media_kind": "video", "media_id": "vid-shared", "prompt": "Gouache"},
            "temporal": {
                "source_type": "video",
                "media_kind": "video",
                "media_id": "vid-shared",
                "shared_with_visual": True,
                "use_video_reference": True,
                "prompt": "Slow macro dolly",
            },
        },
    }
    res_shared = compile_scene_prompt(proj_shared, scene_short, style_key, [], [])
    assert res_shared.ordered_video_media_ids == ["vid-shared"]
    assert "both visual style" in res_shared.compiled_prompt.lower()
    assert "Temporal style (motion, camera & pacing): Slow macro dolly." in res_shared.compiled_prompt

    # 2. Separate Visual & Temporal reference videos on <=10s clip -> both videos passed
    proj_sep = {
        "style_bible": {"visual_style": "Felt miniature"},
        "style_config": {
            "visual": {"source_type": "video", "media_kind": "video", "media_id": "vid-vis", "prompt": "Felt"},
            "temporal": {
                "source_type": "video",
                "media_kind": "video",
                "media_id": "vid-tmp",
                "shared_with_visual": False,
                "use_video_reference": True,
                "prompt": "12fps stop-motion",
            },
        },
    }
    res_sep_short = compile_scene_prompt(proj_sep, scene_short, style_key, [], [])
    assert res_sep_short.ordered_video_media_ids == ["vid-vis", "vid-tmp"]
    assert "first reference video for visual style" in res_sep_short.compiled_prompt
    assert "second reference video strictly for temporal style" in res_sep_short.compiled_prompt

    # 3. Separate Visual & Temporal videos on 12s clip -> Omni 1-video cap keeps temporal video + visual keyframe
    scene_long = dict(scene_short, duration_sec=12)
    res_sep_long = compile_scene_prompt(proj_sep, scene_long, style_key, [], [])
    assert res_sep_long.ordered_video_media_ids == ["vid-tmp"]
    assert "m-kf" in res_sep_long.ordered_media_ids
    assert any("at most 1 reference video" in w for w in res_sep_long.warnings)


def test_compile_visual_and_temporal_reference_videos():
    style_key = {
        "id": "sk-1",
        "kind": "style_key",
        "name": "Master Style Key",
        "description": "Visual keyframe",
        "media_id": "m-kf",
    }
    base_scene = {
        "duration_sec": 8,
        "action_prompt": "[0-4s] Character walks forward. [4-8s] Looks up at sky.",
        "on_screen_text": "",
        "audio_prompt": "Soft breeze",
    }

    # 1. Single shared reference video for both visual & temporal
    proj_shared = {
        "style_bible": {"visual_style": "Felt diorama"},
        "style_config": {
            "visual": {"source_type": "video", "media_kind": "video", "media_id": "vid-shared", "prompt": "Felt look"},
            "temporal": {
                "source_type": "video",
                "media_kind": "video",
                "media_id": "vid-shared",
                "shared_with_visual": True,
                "use_video_reference": True,
                "prompt": "12fps stop-motion cadence",
            },
        },
    }
    res_shared = compile_scene_prompt(proj_shared, base_scene, style_key, [], [])
    assert res_shared.ordered_video_media_ids == ["vid-shared"]
    assert "both visual style" in res_shared.compiled_prompt.lower()
    assert "12fps stop-motion cadence" in res_shared.compiled_prompt

    # 2. Two distinct reference videos on 8s clip -> both attached
    proj_two = {
        "style_bible": {"visual_style": "Gouache storybook"},
        "style_config": {
            "visual": {"source_type": "video", "media_kind": "video", "media_id": "vid-vis", "prompt": "Gouache"},
            "temporal": {
                "source_type": "video",
                "media_kind": "video",
                "media_id": "vid-tmp",
                "shared_with_visual": False,
                "use_video_reference": True,
                "prompt": "Slow macro dolly",
            },
        },
    }
    res_two_short = compile_scene_prompt(proj_two, base_scene, style_key, [], [])
    assert res_two_short.ordered_video_media_ids == ["vid-vis", "vid-tmp"]
    assert "first reference video for visual style" in res_two_short.compiled_prompt
    assert "second reference video strictly for temporal style" in res_two_short.compiled_prompt

    # 3. Two distinct reference videos on 12s clip -> Omni max-1-video cap enforced cleanly
    long_scene = dict(base_scene, duration_sec=12)
    res_two_long = compile_scene_prompt(proj_two, long_scene, style_key, [], [])
    assert res_two_long.ordered_video_media_ids == ["vid-tmp"]
    assert "m-kf" in res_two_long.ordered_media_ids
    assert any("at most 1 reference video" in w for w in res_two_long.warnings)
