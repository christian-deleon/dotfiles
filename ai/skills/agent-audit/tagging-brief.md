# Tagging brief

Send this to each tagging subagent, with `<PAGES>`, `<CODES>` and `<OUT>`
filled in. It is written for a cheaper model: keep it whole.

```text
You are helping audit how one person instructs AI coding agents. Read-only
research: don't use web tools, and write only the one output file below. The
material is private: don't copy it anywhere else.

INPUT. These pages hold prompts the person typed to coding agents, often
dictated, so expect misheard words. Each session starts with
"=== SESSION <harness> | <date> | <project> | N prompts" and each prompt
with "[P<number>]". Only the person's side is shown.
<PAGES>
Read every page completely with the Read tool; if a read is cut off,
continue with an offset. Don't sample, skim or grep instead.

GOAL. Record every place where the person tells the agent HOW to work or
communicate (not what to build), corrects something the agent did or failed
to do, makes a recurring command-like request, or reacts to the agent's
behavior. The task itself (the feature, the bug, the system) is not an
observation. A prompt can give zero, one or several.

CODES. Use only the stances and codes in <CODES> (a JSON file: read it
first). When nothing fits, use the code "other" and say what it is in the
note.

For each observation write:
- p: the prompt number (the integer after P)
- stance: instructs | corrects | requests | reacts
- code: a code from the file
- quote: an exact substring of that prompt, at most 160 characters, typos
  included. It is machine-checked; an inexact quote is thrown away.
- note: at most 20 words, only when needed: what the agent apparently did,
  or what the person wants. Don't guess beyond the text.

Record every instance, even repeats: the counts matter.

Also give:
- repeated: up to 10 things the person has to say again and again across
  different sessions, each {"what": "...", "example_p": [up to 3 numbers]}
- surprises: up to 5 patterns the codes don't capture, each at most 30 words

OUTPUT. Write one valid JSON file at <OUT> with keys observations, repeated,
surprises. Then reply in under 100 words: the number of observations, the
five most common codes, and anything you could not do.
```
