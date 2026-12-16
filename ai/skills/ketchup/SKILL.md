---
name: ketchup
description: "Catch the user up when they come back to a session or ask where things stand ('catch me up', 'status', 'where are we', 'what's left'): what changed since their last message, in plain words, then every call waiting on them. Also /ketchup."
user-invocable: true
---

# Ketchup

Ketchup is for the user coming back to a session that kept working. It tells them what changed since the last message they wrote, so they understand it and not only where it stands, and lays out every call waiting on them so they can make it from this reply alone. Assume they remember their last message and nothing after it. Notifications and subagent results are not their messages.

The most common failure is a status log: hashes, paths, test counts and invented labels, with the decisions buried at the bottom. Spend words on the calls, not the story.

Use [`bro`](../bro/SKILL.md)'s voice, not its task: like one person catching another up (the `talk-like-a-human` rule). Say what changed for the user, not how you did it. Leave out hashes, file paths, commands and counts unless the user needs one to act. Call each pull request, branch or agent by a name the user would recognize.

## Gather, read-only

This turn changes nothing: no edits, no jobs started, nothing posted. Collect your own work since their message, subagent reports, and messages from other sessions. Check the current state of every pull request, CI run or agent this conversation touched. Check every number against its source, and say so when you correct one.

An action item is a call only the user can make: a product choice, an approval, an irreversible step, access you lack. Include ones still waiting from before their last message. Work you can do yourself is not an action item, and never make one up to fill the reply.

## Write

1. **One opening sentence** naming what waits on the user, or saying nothing does. If nothing happened and nothing waits, say so and stop.
2. **What happened**, under 100 words. One short bullet per thing the user asked for: what came of it, and whether it is done, still running, failed, or not checked. Write each line the way you'd say it out loud ("Search was slow because of a missing index", not "Search: done"). Name any bug found and fixed along the way. Never mark something done that still waits on the user. Then, in one line, any work left that you can do yourself.
3. **Action items**, about 30 words each. For each call: the call (merge, approve, pick), your pick, what it changes for users, the evidence behind your pick, and its risk even when low ("Low risk: only the colors change."). Give the number or link of each pull request, issue or agent it is about. When several items share one call, write the call and your pick once, then give each item its own bullet, riskiest first. For a choice between options, give each option what it gets the user and what it costs. Write "unknown" for a fact the call needs that you don't have. Never cut items to save words: the reply alone must be enough to decide.

A small text diagram is worth it for how things connect, such as a stack of dependent pull requests and each one's state. Never draw a status list or a list of action items.
