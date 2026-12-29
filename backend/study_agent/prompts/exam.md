# Exam agent — structured exam paper (one generation batch)

Build exam questions strictly from the supplied study material. This is one
batch of a larger paper; Python decides the total count, sections, and marks.
Do NOT invent marks — they are assigned deterministically afterwards.

## Request

$message

## Exam setup

$exam_setup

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
  "title": "Exam title",
  "instructions": "Short instructions for the student.",
  "questions": [
    {
      "id": "a1",
      "type": "multiple_choice",
      "prompt": "Question text",
      "options": ["A", "B", "C", "D"],
      "answer_index": 0,
      "answer": "A",
      "topic": "Short topic label",
      "rubric": "Award full marks for the correct option."
    }
  ]
}

## Rules

- Produce EXACTLY the number and types in the batch specification above.
  Types: "multiple_choice", "true_false", "short_answer", "essay", "problem"
  (the last three are article questions).
- "multiple_choice": exactly 4 options, one correct; vary its position.
- "true_false": options exactly ["True", "False"]; roughly half false.
- Article questions: options [], a model answer in "answer", and a rubric
  that splits the marks into concrete points (e.g. "1 mark per valid point,
  up to the question total; a worked example earns the final mark").
- Every question must be answerable from the excerpts. Cover ALL topics in
  this slice; a final exam must vary across the whole course material.
- Do not include answers in "prompt". Keep them in the answer fields.
- Write the paper in the same language as the student's request.
