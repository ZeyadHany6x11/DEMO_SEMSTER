"""Video planner agent: lesson script and scene plan, queued for real rendering."""

from __future__ import annotations

import re
from typing import Any

from .. import retrieval
from ..prompts import render_prompt
from ..video_render import (clamp_duration_minutes, enumeration_items,
                            normalize_scene_timeline)
from .base import (
    AgentContext,
    AgentOutput,
    AgentUnavailable,
    call_model,
    citations_for,
    parse_json_object,
    unavailable_output,
)
from .routing import parse_duration_minutes

AGENT_ID = "video"


_VISUAL_KINDS = {"bullets", "steps", "flow", "equation", "code", "table", "summary", "checkpoint", "title"}


def _text_list(value: Any, limit: int = 12) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()][:limit]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def _normalize_checkpoint(raw: Any) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    question = str(raw.get("question") or "").strip()
    if not question:
        return None
    try:
        pause = float(raw.get("pause_seconds") or 4)
    except (TypeError, ValueError):
        pause = 4.0
    return {
        "question": question,
        "options": _text_list(raw.get("options"), 6),
        "answer": str(raw.get("answer") or "").strip(),
        "explanation": str(raw.get("explanation") or "").strip(),
        "pause_seconds": max(2.5, min(10.0, pause)),
    }


def _normalize_visual(raw: dict[str, Any]) -> dict[str, Any]:
    """Structured, renderable visual data (dynamic, from the model plan)."""

    visual = raw.get("visual") if isinstance(raw.get("visual"), dict) else {}
    kind = str(raw.get("kind") or raw.get("visual_type") or visual.get("type") or "").strip().lower()
    if isinstance(raw.get("visual"), str) and ("->" in raw["visual"] or "→" in raw["visual"]):
        kind = "flow"
    data: dict[str, Any] = {"type": kind if kind in _VISUAL_KINDS else "bullets"}
    for key in ("items", "steps", "points"):
        items = _text_list(visual.get(key) or raw.get(key))
        if items:
            data["items"] = items
            break
    if "items" not in data and isinstance(raw.get("visual"), str) and kind == "flow":
        data["items"] = [part.strip() for part in re.split(r"->|→", raw["visual"]) if part.strip()][:8]
    if visual.get("equation") or raw.get("equation"):
        data["equation"] = str(visual.get("equation") or raw.get("equation")).strip()
        data["type"] = "equation"
    if visual.get("code") or raw.get("code"):
        data["code"] = str(visual.get("code") or raw.get("code"))
        data["type"] = "code"
    rows = visual.get("rows") or raw.get("rows")
    if isinstance(rows, list) and rows:
        data["rows"] = [
            [str(cell).strip() for cell in row] if isinstance(row, list) else [str(row).strip()]
            for row in rows[:12]
        ]
        data["type"] = "table"
    return data


def _visual_label(raw: dict[str, Any], data: dict[str, Any]) -> str:
    """One-line human description of the scene visual for the web UI."""

    if isinstance(raw.get("visual"), str) and raw["visual"].strip():
        return " ".join(raw["visual"].split())[:200]
    items = data.get("items") or []
    if data.get("equation"):
        return f"Equation: {data['equation']}"[:200]
    if items:
        joiner = " → " if data.get("type") == "flow" else " · "
        return joiner.join(items)[:200]
    return str(data.get("type") or "bullets").replace("_", " ").title()


def _normalize_scenes(raw_scenes: Any) -> list[dict[str, Any]]:
    scenes: list[dict[str, Any]] = []
    if not isinstance(raw_scenes, list):
        return scenes
    for index, raw in enumerate(raw_scenes[:20], start=1):
        if not isinstance(raw, dict):
            continue
        narration = str(raw.get("spoken_text") or raw.get("narration") or "").strip()
        title = str(raw.get("title") or f"Scene {index}").strip()
        checkpoint = _normalize_checkpoint(raw.get("checkpoint"))
        if not narration and not title and not checkpoint:
            continue
        on_screen = _text_list(raw.get("on_screen_text") or raw.get("bullets"), 8)
        visual_data = _normalize_visual(raw)
        # Richer slide content: subtitle line, keyword chips, example callout.
        subtitle = str(raw.get("subtitle") or visual_data.get("subtitle") or "").strip()[:140]
        keywords = _text_list(raw.get("keywords") or visual_data.get("keywords"), 4)
        example = str(raw.get("example") or visual_data.get("example") or "").strip()[:220]
        if subtitle:
            visual_data["subtitle"] = subtitle
        if keywords:
            visual_data["keywords"] = keywords
        if example:
            visual_data["example"] = example
        if checkpoint:
            visual_data["type"] = "checkpoint"
        if not on_screen and visual_data.get("items"):
            on_screen = visual_data["items"][:8]
        # Enumeration guard: everything narration lists must be on screen
        # (e.g. "combines linguistics, computer science, mathematics, and
        # statistics" -> all four items, never missing math/statistics).
        if visual_data["type"] in {"bullets", "title", "summary", "steps"}:
            known = {item.strip().lower() for item in on_screen}
            for extra in enumeration_items(narration):
                if extra.strip().lower() not in known and len(on_screen) < 8:
                    on_screen.append(extra)
                    known.add(extra.strip().lower())
            if on_screen:
                visual_data["items"] = on_screen
        scenes.append(
            {
                "index": index,
                "title": title,
                "kind": visual_data["type"],
                "narration": narration,
                "spoken_text": narration,
                "on_screen_text": on_screen,
                # `visual` stays a human-readable string: the web UI renders
                # it directly, and an object there crashes React. The
                # structured data the renderer needs lives in `visual_data`.
                "visual": _visual_label(raw, visual_data),
                "visual_data": visual_data,
                "subtitle": subtitle,
                "keywords": keywords,
                "example": example,
                "checkpoint": checkpoint,
            }
        )
    return scenes


def run(ctx: AgentContext) -> AgentOutput:
    if not ctx.files:
        return AgentOutput(
            agent=AGENT_ID,
            content=(
                "Choose a file from **Study context** first, then ask for a video lesson. "
                "I can plan a short lesson script and scene breakdown from your material."
            ),
            tool_label="Waiting for a file",
            tool_status="error",
        )

    ready_files = [file for file in ctx.files if file.get("status") in {"READY", "PARTIALLY_PROCESSED"}]
    if not ready_files:
        return AgentOutput(
            agent=AGENT_ID,
            content="The selected file is not ready for lesson planning yet. Wait for processing to finish or retry.",
            tool_label="Video planning unavailable",
            tool_status="error",
            error="No ready files selected.",
        )

    duration = clamp_duration_minutes(parse_duration_minutes(ctx.message, default=7))
    material_parts: list[str] = []
    references: list[retrieval.RetrievedChunk] = []
    for file in ready_files:
        text, refs = retrieval.whole_document_context(ctx.owner_id, str(file["id"]), max_chars=7000)
        if text:
            material_parts.append(f"# {file.get('name')}\n{text}")
            references.extend(refs)
    material = "\n\n".join(material_parts)
    if not material.strip():
        return AgentOutput(
            agent=AGENT_ID,
            content="No extractable text was found in the selected file, so I cannot plan a grounded lesson.",
            tool_label="Video planning failed",
            tool_status="error",
            error="No material available.",
        )

    file_names = ", ".join(str(file.get("name")) for file in ready_files)
    scene_budget = max(5, min(18, round(duration * 1.9)))
    word_budget = duration * 120
    prompt = render_prompt(
        "video",
        message=(
            f"{ctx.message}\nRequested duration: {duration} minutes. "
            f"Plan about {scene_budget} scenes (including 1-2 checkpoint scenes) and about "
            f"{word_budget} spoken words in total (roughly {word_budget // scene_budget} words "
            "per scene). The renderer times visuals from the actual narration audio, so the "
            "word budget is what controls the final duration."
        ),
        file_names=file_names,
        context=material,
    )
    try:
        raw_text = call_model(ctx, prompt)
    except AgentUnavailable as exc:
        return unavailable_output(AGENT_ID, str(exc), "Video planning failed")

    data = parse_json_object(raw_text)
    if not data:
        return AgentOutput(
            agent=AGENT_ID,
            content="I could not produce a structured lesson plan. Please retry with the topic and duration.",
            tool_label="Video planning failed",
            tool_status="error",
            error="The model response was not valid JSON.",
        )
    scenes = _normalize_scenes(data.get("scenes"))
    if not scenes:
        return AgentOutput(
            agent=AGENT_ID,
            content="The lesson plan did not include usable scenes. Please retry.",
            tool_label="Video planning failed",
            tool_status="error",
            error="No scenes were produced.",
        )

    title = str(data.get("title") or f"Video lesson — {ready_files[0].get('name')}").strip()
    # The student's requested duration wins; the model's number is advisory
    # and always clamped to the supported range.
    planned_duration = clamp_duration_minutes(data.get("duration_minutes") or duration)
    if abs(planned_duration - duration) > 2:
        planned_duration = duration
    objectives = data.get("learning_objectives")
    if not isinstance(objectives, list):
        objectives = []
    scenes = normalize_scene_timeline(scenes, planned_duration * 60.0)
    metadata = {
        "title": title,
        "duration_minutes": planned_duration,
        "learning_objectives": [str(item).strip() for item in objectives if str(item).strip()][:8],
        "scenes": scenes,
        "status": "SCRIPTED",
        "render_state": "queued",
        "file_ids": [str(file["id"]) for file in ready_files],
        "file_names": [str(file.get("name")) for file in ready_files],
        "note": "Lesson script ready. A background job is queued to render the narrated MP4; the lesson is complete only after the rendered video is stored.",
    }
    def _outline_line(scene: dict[str, Any]) -> str:
        kind = scene.get("kind") or "bullets"
        detail = ""
        if kind == "checkpoint" and scene.get("checkpoint"):
            detail = f"Checkpoint: {scene['checkpoint'].get('question', '')}"
        elif scene.get("on_screen_text"):
            detail = "; ".join(scene["on_screen_text"][:3])
        else:
            detail = scene["narration"][:100]
        return (
            f"{scene['index']}. **{scene['title']}** "
            f"(~{int(scene['start_seconds'])}s–{int(scene['end_seconds'])}s, {kind}) — {detail}"
        )

    outline = "\n".join(_outline_line(scene) for scene in scenes)
    content = (
        f"I prepared a **{planned_duration}-minute lesson plan** for {file_names}: **{title}**.\n\n"
        f"{outline}\n\n"
        "> **Render status:** The lesson script and scene plan are ready. A background job has been "
        "queued to render the narrated MP4; this card updates when the video is stored, or reports "
        "the actual error if rendering fails."
    )
    return AgentOutput(
        agent=AGENT_ID,
        content=content,
        citations=citations_for(references),
        tool_label="Prepared lesson plan and queued rendering",
        artifact_type="video_plan",
        artifact_title=title,
        artifact_status="SCRIPTED",
        artifact_metadata=metadata,
    )
