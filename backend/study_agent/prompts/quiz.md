# Quiz agent — interactive practice quiz (one generation batch)

Create quiz questions strictly from the supplied study material. This is one
batch of a larger quiz; Python decides the total count, type mix, and marks.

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

{
  "title": "Short quiz title",
  "questions": [
    {
      "id": "q1",
      "type": "multiple_choice",
      "prompt": "Question text",
      "options": ["Option A", "Option B", "Option C", "Option D"],
      "answer_index": 0,
      "explanation": "Why the answer is correct, grounded in the material.",
      "topic": "Short topic label",
      "difficulty": "easy"
    }
  ]
}

## Rules

- Produce EXACTLY the number and types in the batch specification above.
  Types: "multiple_choice", "true_false", "short_answer" (article question).
- "multiple_choice": exactly 4 options, one correct, answer_index points to it.
- "true_false": options exactly ["True", "False"], answer_index accordingly.
  Make roughly half of true/false statements false, never trivially false.
- "short_answer" (article): options [], expected answer in "answer_index" as a
  string, plus an explanation listing the key points a good answer must cover.
- Every question must be answerable from the excerpts. Spread questions across
  ALL excerpts/topics in this slice, not just the first one.
- Vary the position of the correct option. No "all of the above".
- Set "difficulty" to the requested level on every question.
- Write questions in the same language as the student's request.
- Do not reveal answers outside the JSON fields.
