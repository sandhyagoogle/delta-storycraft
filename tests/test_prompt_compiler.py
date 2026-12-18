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
    # Word-count estimate fallback when TTS not yet generated (realistic 1.95 wps + 0.8s breathing room)
    est = compute_recommended_duration(" ".join(["word"] * 22), tts_duration_sec=None)
    assert est == 13


def test_deprecated_tags_stripped():
    cleaned = sanitize_prompt_text("Use <FIRST_FRAME> and <IMAGE_REF_1> [# Sources: x] to animate Arthur.")
    assert "<FIRST_FRAME>" not in cleaned
    assert "<IMAGE_REF_1>" not in cleaned
    assert "[# Sources" not in cleaned
    assert "animate Arthur." in cleaned


def test_compile_enforces_six_image_cap_and_natural_language_binding():
    project = {
        "style_guide": {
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


def test_compile_ignores_legacy_temporal_video_and_preserves_visual_and_character_videos():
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

    # 1. Visual reference video binds strictly for visual style; legacy temporal video ref is ignored
    proj_vis_and_legacy_tmp = {
        "style_guide": {"visual_style": "Gouache storybook"},
        "style_config": {
            "visual": {"source_type": "video", "media_kind": "video", "media_id": "vid-vis", "prompt": "Gouache"},
            "temporal": {
                "source_type": "video",
                "media_kind": "video",
                "media_id": "vid-legacy-tmp",
                "shared_with_visual": False,
                "use_video_reference": True,
                "analysis": {"motion_summary": "Legacy extracted motion DNA"},
                "prompt": "Slow macro dolly",
            },
        },
    }
    res_vis = compile_scene_prompt(proj_vis_and_legacy_tmp, scene_short, style_key, [], [])
    assert res_vis.ordered_video_media_ids == ["vid-vis"]
    assert "vid-legacy-tmp" not in res_vis.ordered_video_media_ids
    assert "strictly for temporal style" not in res_vis.compiled_prompt
    assert "Extracted temporal motion DNA" not in res_vis.compiled_prompt
    assert "for visual style" in res_vis.compiled_prompt
    assert "Temporal style (motion, camera & pacing): Slow macro dolly." in res_vis.compiled_prompt

    # 2. Legacy temporal-only video ref is never attached, freeing the 1-video slot on 12s clips for Character Personas
    char_asset = {
        "id": "char-1",
        "kind": "character",
        "name": "Elena",
        "description": "Explorer in navy wool coat",
        "media_id": "m-elena",
        "character_profile": {
            "character_video_media_id": "vid-elena",
            "use_video_reference": True,
        },
    }
    proj_tmp_only = {
        "style_guide": {"visual_style": "Felt miniature"},
        "style_config": {
            "visual": {"source_type": "prompt", "media_kind": "image", "media_id": "m-kf", "prompt": "Felt"},
            "temporal": {
                "source_type": "video",
                "media_kind": "video",
                "media_id": "vid-legacy-tmp",
                "use_video_reference": True,
                "prompt": "12fps stop-motion",
            },
        },
    }
    scene_long = dict(scene_short, duration_sec=12)
    res_long = compile_scene_prompt(proj_tmp_only, scene_long, style_key, [char_asset], [])
    assert res_long.ordered_video_media_ids == ["vid-elena"]
    assert "vid-legacy-tmp" not in res_long.ordered_video_media_ids
    assert "for character Elena" in res_long.compiled_prompt
    assert "Temporal style (motion, camera & pacing): 12fps stop-motion." in res_long.compiled_prompt


def _assert_four_part_order(prompt: str) -> None:
    i_ref = prompt.index("REFERENCES")
    i_seq = prompt.index("SEQUENCE")
    i_shot = prompt.index("EACH SHOT")
    i_snd = prompt.index("SOUND")
    assert i_ref < i_seq < i_shot < i_snd


def test_compile_enforces_four_part_references_sequence_each_shot_sound_structure():
    project = {
        "style_guide": {
            "visual_style": "Painterly storybook gouache",
            "temporal_style": "Unhurried 35mm glides with quiet emotional beats",
        },
        "style_config": {
            "visual": {"source_type": "prompt", "prompt": "Painterly storybook gouache", "media_id": "m-sk"},
            "temporal": {"source_type": "prompt", "prompt": "Unhurried 35mm glides with quiet emotional beats"},
            "audio": {"source_type": "prompt", "prompt": "Warm acoustic guitar and hushed room tone"},
        },
    }
    style_key = {
        "id": "sk-1",
        "kind": "style_key",
        "name": "Master Style Key",
        "description": "Gouache look",
        "media_id": "m-sk",
    }
    assets = [
        {
            "id": "loc-1",
            "kind": "location",
            "name": "Hallway",
            "description": "Narrow wood-paneled hall looking into bedroom doorway",
            "media_id": "m-loc",
        },
        {
            "id": "char-1",
            "kind": "character",
            "name": "Boy",
            "description": "Freckled boy in wool coat and boots",
            "media_id": "m-boy",
        },
    ]
    structured_scene = {
        "duration_sec": 12,
        "action_prompt": (
            "SEQUENCE: Two setups, one cut in continuous real time; hall stays still while gaze leads the cut.\n"
            "Shot 1 [0-6s]: Start frame: Over the boy's shoulder in the hall looking toward the bedroom doorway. "
            "Action: He steps quietly forward; footsteps stop as his eyes lift to meet the doctor's gaze. "
            "Ends on: His eyes lift cleanly to trigger the cut.\n"
            "Shot 2 [6-12s]: Start frame: Medium close-up on dad in the doorway. "
            "Action: In silence, camera drifts closer as dad lowers his eyes; only then does a hand rest on his shoulder. "
            "Ends on: Still emotional hold on dad's lowered gaze."
        ),
        "on_screen_text": "",
        "audio_prompt": "First a soft distant cough, then quiet footsteps on wood, then silence letting the reaction land",
    }

    res = compile_scene_prompt(project, structured_scene, style_key, assets, [])
    prompt = res.compiled_prompt
    _assert_four_part_order(prompt)
    assert "establishes where the camera stands" in prompt
    assert "locks face, proportions, and costume" in prompt
    assert "Two setups, one cut in continuous real time" in prompt
    assert "Shot 1 [0-6s]:" in prompt
    assert "Start frame: Over the boy's shoulder" in prompt
    assert "Action: He steps quietly forward" in prompt
    assert "Ends on: His eyes lift cleanly to trigger the cut." in prompt
    assert "Shot 2 [6-12s]:" in prompt
    assert "First a soft distant cough, then quiet footsteps on wood" in prompt


def test_single_line_sequence_and_shots_are_never_swallowed():
    """Single-line 'SEQUENCE: ... Shot 1 [0-5s]: ... Shot 2 [5-9s]: ...' prompts must parse cleanly without blank Action lines."""
    project = {"style_guide": {"visual_style": "35mm cinema"}}
    style_key = {"id": "sk", "kind": "style_key", "name": "Master Style Key", "description": "Look", "media_id": "m-sk"}
    scene = {
        "duration_sec": 9,
        "action_prompt": (
            "SEQUENCE: Two setups inside the stone chamber; walls stay rigidly anchored. "
            "Shot 1 [0-5s]: Start frame: Wide shot on the dais. Action: Golden light radiates outward from the boy's open palms. Ends on: Warm glow fades, triggering cut. "
            "Shot 2 [5-9s]: Start frame: Close-up of the boy breathing deeply. Action: He exhales steadily holding the stone. Ends on: Calm unbroken hold."
        ),
        "audio_prompt": "Soft wind rush and warm harmonic chime",
    }
    compiled = compile_scene_prompt(project, scene, style_key, [], []).compiled_prompt
    _assert_four_part_order(compiled)
    assert "Two setups inside the stone chamber" in compiled
    assert "Shot 1 [0-5s]:" in compiled
    assert "Action: Golden light radiates outward" in compiled
    assert "Shot 2 [5-9s]:" in compiled
    assert "Action: He exhales steadily" in compiled
    assert "- Action: \n" not in compiled
