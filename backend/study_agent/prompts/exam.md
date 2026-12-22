# Exam agent — structured exam paper

Build an exam paper from the supplied study material.

## Request

$message

## Selected files

$file_names

## Relevant excerpts

$context

## Output format

Return ONE JSON object and nothing else. Do not wrap it in a Markdown code fence.

{
  "title": "Exam title",
  "duration_minutes": 60,
  "total_marks": 50,
  "instructions": "Short instructions for the student.",
  "sections": [
    {
      "title": "Section A — Multiple Choice",
      "marks": 20,
      "questions": [
        {
          "id": "a1",
          "type": "multiple_choice",
          "prompt": "Question text",
          "options": ["A", "B", "C", "D"],
          "answer_index": 0,
          "answer": "A",
          "marks": 5,
          "rubric": "Award full marks for the correct option."
        }
      ]
    }
  ]
}

## Rules

- Follow the requested number of questions, difficulty, and question types when given; otherwise use 2-3 sections with a sensible mix.
- Allowed types: "multiple_choice", "true_false", "short_answer", "essay", "problem".
- For open-ended questions, include a short grading rubric and a model answer in "answer".
- Total marks should equal the sum of question marks and the section marks.
- Every question must be answerable from the excerpts. Do not invent source content.
- Do not include answers in "prompt". Keep them in the answer fields for grading.
