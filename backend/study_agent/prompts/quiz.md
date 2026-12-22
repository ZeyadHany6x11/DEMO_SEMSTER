# Quiz agent — interactive practice quiz

Create a short practice quiz strictly from the supplied study material.

## Request

$message

## Selected files

$file_names

## Relevant excerpts

$context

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

- Default to 4 questions unless the request asks for a different count (maximum 8).
- Allowed question types: "multiple_choice", "true_false", "short_answer", "fill_blank".
- For "true_false", provide exactly two options ["True", "False"] and set answer_index accordingly.
- For "short_answer" and "fill_blank", set "options" to [] and provide the expected answer in "answer_index" as a string.
- Every question must be answerable from the excerpts. If an excerpt is missing a topic, do not ask about it.
- Vary difficulty when possible. Keep prompts clear and unambiguous.
- Do not reveal the answers outside the JSON fields.
