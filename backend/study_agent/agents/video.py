"""Video planner agent: lesson script and scene plan, queued for real rendering."""

from __future__ import annotations

from typing import Any

from .. import retrieval
from ..prompts import render_prompt
from ..video_render import normalize_scene_timeline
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


def _normalize_scenes(raw_scenes: Any) -> list[dict[str, Any]]:
    scenes: list[dict[str, Any]] = []
    if not isinstance(raw_scenes, list):
        return scenes
    for index, raw in enumerate(raw_scenes[:20], start=1):
        if not isinstance(raw, dict):
            continue
        narration = str(raw.get("narration") or "").strip()
        title = str(raw.get("title") or f"Scene {index}").strip()
        if not narration and not title:
            continue
        try:
            start = float(raw.get("start_seconds") or 0)
            end = float(raw.get("end_seconds") or 0)
        except (TypeError, ValueError):
            start, end = 0.0, 0.0
        raw_text = raw.get("on_screen_text")
        on_screen = [str(item).strip() for item in raw_text if str(item).strip()] if isinstance(raw_text, list) else []
        scenes.append(
            {
                "index": index,
                "title": title,
                "start_seconds": max(0, int(start)),
                "end_seconds": max(0, int(end)),
                "narration": narration,
                "on_screen_text": on_screen[:8],
                "visual": str(raw.get("visual") or "").strip(),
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

    duration = parse_duration_minutes(ctx.message, default=7)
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
    prompt = render_prompt(
        "video",
        message=f"{ctx.message}\nRequested duration: {duration} minutes",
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
    try:
        planned_duration = int(data.get("duration_minutes") or duration)
    except (TypeError, ValueError):
        planned_duration = duration
    objectives = data.get("learning_objectives")
    if not isinstance(objectives, list):
        objectives = []
    planned_duration = max(1, planned_duration)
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
    outline = "\n".join(
        f"{scene['index']}. **{scene['title']}** ({scene['start_seconds']}s–{scene['end_seconds']}s) — {scene['visual'] or scene['narration'][:100]}"
        for scene in scenes
    )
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
