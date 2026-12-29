# Video planner agent — lesson script and scene plan

Plan an educational video lesson from the supplied material.

## Request

$message

## Selected files

$file_names

## Source excerpts

$context

## Output format

Return ONE JSON object and nothing else. Do not wrap it in a Markdown code fence.

{
  "title": "Lesson title",
  "duration_minutes": 7,
  "learning_objectives": ["..."],
  "scenes": [
    {
      "index": 1,
      "title": "Scene title",
      "start_seconds": 0,
      "end_seconds": 45,
      "narration": "Spoken narration for this scene.",
      "on_screen_text": ["Bullet 1", "Bullet 2"],
      "visual": "Diagram/animation description suitable for educational visuals."
    }
  ]
}

## Rules

- Respect the requested duration (default 7 minutes). Scene times must cover the duration contiguously.
- Use clear, accurate narration grounded in the source excerpts. Do not add facts absent from the material.
- Prefer diagram-style visuals: labelled diagrams, flow arrows, highlighted equations, step lists. Avoid photorealistic footage.
- Include simple worked examples if the student asked for them and the material supports them.
- Output is a script and scene plan; narration audio and the MP4 are produced by a separate renderer. Do not claim that a rendered video already exists.
