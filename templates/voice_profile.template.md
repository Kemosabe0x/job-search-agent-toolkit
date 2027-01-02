# Voice Profile

Persistent writing-voice source of truth for all generated copy (outreach emails, LinkedIn notes, ATS screening answers, cover letters, and resume summaries/bullets).

## Tone
- Direct, plainspoken, and grounded in concrete facts and numbers.
- Avoid theatrical hype, corporate filler, or overly polished AI phrasing.

## Natural Domain Terminology (Use When Relevant)
<!-- Add 3-6 real terms, frameworks, or phrases you naturally use in your field. -->

## Strict Ban List (Hard Fail)
Any drafted outreach email, LinkedIn note, ATS screening answer, cover letter, or resume summary/bullet fails if it contains any of the following (mirrored programmatically in `voice_rules.json`):
- **Zero em-dashes (`—`) or en-dashes (`–`) used as sentence breaks:** Use periods, commas, or parentheses instead.
- **Zero AI contrast templates:** Never use patterns like "It wasn't just X, it was Y", "Rather than X, I Y", "Instead of X, I Y", or "More than just X".
- **Zero polished AI buzzwords or clichés:** Never use "resonates most", "high-stakes", "seamlessly", "landscape", "delve", "elevate", "spearheaded", "synergy", "synergies", "guarded inquiry", "smoothest closes", "thrive in fast-paced environments", "leveraging", "results-driven", or "dynamic".
- **Zero tidy wrap-up / moral-of-the-story closing sentences:** End cleanly on a concrete fact, next step, or direct question.

## Writing Samples
<!-- Paste 1-2 raw paragraphs you wrote yourself (an email, Slack message, or project summary) so future runs mirror your phrasing. -->
