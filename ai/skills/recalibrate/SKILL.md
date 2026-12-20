---
name: recalibrate
description: "Re-deliver your last response on a corrected heading after the user reacts to parts of it with new context, missing pieces, side thoughts, or a shift in direction — pulling the whole response onto the tighter heading without dropping the big picture or playing whack-a-mole. Use for /recalibrate or 'let's recalibrate'."
argument-hint: "[notes, corrections, extra context, or side thoughts]"
user-invocable: true
---

# Recalibrate

Recalibrate is a heading-adjustment loop inside a deep conversation. Your last
reply and the user's mental model already share most of the ground, and the
user just poked at the pieces that stood out — adding context, filling gaps,
tossing in a fresh thought, or nudging the direction — to pull the whole thing
onto a tighter heading before moving on. Return that same response (the
overview, architecture, breakdown, or design under discussion) re-derived on
the corrected heading as one complete read, bringing your own thinking along
that heading too.

The most common failure is dropping the big picture to reply piecemeal to the
user's notes, or turning the turn into a meta-summary about the conversation.
The second is the anti-repetition reflex: skipping sections you covered last
turn, which forces the user to stitch two turns together when they may have
skimmed for outliers or stopped reading once the last reply drifted. The third
is whack-a-mole: patching only the paragraphs the user named while leaving the
rest frozen, even where the same off-heading assumption leaked into
unmentioned sections.

## Input

The user's course-correction notes are:

$ARGUMENTS

When triggered in plain speech ("let's recalibrate…") rather than as
`/recalibrate`, use the rest of the user's message. If no notes were given,
step back over the recent turns, spot where your last reply and the user's
direction drifted apart, and re-deliver your last substantive reply on the
cleanest heading you can, naming any forks that remain.

## Steps

1. **Trace the notes to the heading shift underneath.** The user's reply is a
   sparse, high-leverage sample, not a line-by-line markup: whether they
   skimmed the whole reply for the biggest problems or stopped where it
   drifted, they pushed on the largest things pulling it off course. Find the
   assumption in your model that produced those misses, and check every
   unmentioned section of your last reply for the same assumption. Unmentioned
   parts are neither signed-off nor thrown out: keep what genuinely sits in
   the shared overlap, and reshape everything downstream of the bad assumption
   so one pass pulls the whole response closer (coarse-to-fine).
2. **Check facts, change nothing.** Stay at the current stage of the
   conversation and read-only on files and live systems: no edits, branches,
   commits, or jumps into implementation. Read repo files or docs when needed
   to ground what the user brought up (`facts-first`).
3. **Co-steer on the new heading.** Don't act as a stenographer repeating
   their tweaks back. Once pointed on the corrected heading, think forward
   along it: surface implications, trade-offs, missing pieces, or better
   angles the user didn't name that now come into view. Weave in side thoughts
   that belong on the new heading; set genuinely unrelated tangents aside for
   the bottom rather than bending the design around them.
4. **Re-deliver the whole response at the same altitude.** Override the urge
   to omit sections you already wrote last turn. An architecture overview
   comes back as the updated architecture overview, self-contained, so the
   user can read or skim it top-to-bottom without looking back at the drifted
   turn:
   - **Compass line up front:** One or two plain sentences naming the heading
     shift you heard and what it reshapes downstream, so the user knows on
     line one whether you caught their tune.
   - **The recalibrated response:** Keep the shared overlap recognizable so
     the ground doesn't shift for no reason, rebuild every section touched by
     the new heading, and fold in what you spotted along that heading.
   - **Open forks and parked thoughts at the bottom (only when real):** At
     most one to three remaining places where headings could still diverge,
     each with your current lean ("Taking X as Y rather than Z — say if it's
     Z"), plus one line per parked side thought so nothing vanishes. End with
     a short check on whether we're locked in or running another pass.

While the user keeps replying with course corrections (with or without
repeating `/recalibrate`), stay in this loop and narrow the remaining angle.
Once they confirm the heading is locked in, exit the loop and act at the depth
they asked for (`read-the-request`).
