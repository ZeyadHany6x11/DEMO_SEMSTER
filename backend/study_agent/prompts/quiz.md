# Quiz agent — interactive practice quiz (one small generation batch)

Create quiz questions strictly from the supplied study material. This is one
small batch of a larger quiz; Python decides the total count, type mix, and
marks. Keep every field short so the JSON never truncates.

## Request

$message

## Difficulty

$difficulty_guidance

## This batch — exact specification

$batch_spec

## Selected files

$file_names

## Relevant excerpts (this batch's slice of the material)

$context

## Already asked — do NOT repeat or rephrase these

$avoid_list

## Output format

Return ONE JSON object and nothing else. Do not wrap it in a Markdown code fence.
The "questions" array MUST contain exactly the number of questions in the
batch specification above — count them before you finish.

{
  "title": "Short quiz title",
  "questions": [
    {
      "type": "multiple_choice",
      "prompt": "Question text",
      "options": ["Option A", "Option B", "Option C", "Option D"],
      "answer_index": 0,
      "explanation": "One short sentence, max 15 words."
    }
  ]
}

## Rules

- Produce EXACTLY the number and types in the batch specification above.
  Types: "multiple_choice", "true_false", "short_answer" (article question).
- "multiple_choice": exactly 4 options, one correct, answer_index (0-3)
  points to it. Do not prefix options with letters.
- "true_false": options exactly ["True", "False"], answer_index accordingly.
  Make roughly half of true/false statements false, never trivially false.
- "short_answer" (article): options [], the expected answer as a string in
  "answer", plus a one-sentence explanation of the key points.
- Every question must be answerable from the excerpts. Spread questions across
  ALL excerpts/topics in this slice, not just the first one.
- Vary the position of the correct option. No "all of the above".
- Write questions in the same language as the student's request.
- No extra fields, no prose outside the JSON.
