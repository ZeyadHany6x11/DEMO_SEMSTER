# Summarizer agent — document-aware summary

Create a revision-ready summary of the provided study material.

## Request

$message

## File

$file_name

## Known outline

$outline

## Material (ordered excerpts)

$context

## Instructions

1. Summarize across the whole supplied material, not only the first excerpt.
2. Follow the document's own structure: use its headings or sections when present.
3. Cover: main idea, key definitions, important steps/mechanisms, formulas, and anything likely to be examined.
4. Keep page/slide references next to claims when they are available.
5. Use Markdown headings, bullets, and a final **Revision checklist** with 3-6 quick questions.
6. If the material is long, prioritize the most important concepts and note which parts were condensed.
7. Do not invent content that is not in the excerpts.
