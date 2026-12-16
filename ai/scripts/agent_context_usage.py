#!/usr/bin/env python3
"""Measure how agent context is used, from the local session stores of
Claude Code, Grok Build, OpenCode and Antigravity. Read-only on every store.

  skills   For each technology skill, how many sessions edited its files and
           how many of those had the skill in context. Use it before and
           after a change meant to get skills loaded.
  prompts  Export the prompts the user typed (commands, agent handoffs,
           automated commit-message prompts and model pings dropped) as JSONL,
           for tagging instructions and corrections. The output is private:
           write it outside the repo.
"""
import argparse
import collections
import datetime
import glob
import json
import os
import re
import sqlite3
import sys
import urllib.parse

H = os.path.expanduser
CLAUDE = H('~/.claude')
GROK = H('~/.grok')
OPENCODE_DB = H('~/.local/share/opencode/opencode.db')
AGY = H('~/.gemini/antigravity-cli')

EXT = {'.go': 'go', '.py': 'python', '.rs': 'rust', '.sh': 'bash', '.bash': 'bash',
       '.tf': 'terraform', '.tofu': 'terraform'}
NAMES = [('Dockerfile', 'docker'), ('compose.yaml', 'docker'), ('justfile', 'just'),
         ('.just', 'just'), ('Chart.yaml', 'helm'), ('skaffold.yaml', 'skaffold')]
SKILL_PATH = re.compile(r'/skills/([\w.-]+)/SKILL\.md')
GIT_COMMIT = re.compile(r'\bgit( -C \S+)? commit\b')


def ground(path):
    """Skills whose files `path` is."""
    out = set()
    ext = os.path.splitext(path)[1].lower()
    if ext in EXT:
        out.add(EXT[ext])
    for suffix, skill in NAMES:
        if path.endswith(suffix):
            out.add(skill)
    if ext in ('.yaml', '.yml', '.tpl') and '/templates/' in path:
        out.add('helm')
    if ext in ('.yaml', '.yml'):
        if re.search(r'/(playbooks|roles|inventories|group_vars)/', path):
            out.add('ansible')
        if re.search(r'/(flux|clusters)/', path):
            out.add('flux')
        if re.search(r'/(manifests|k8s|kustomize)/', path):
            out.add('kubernetes')
    return out


def ro(path):
    return sqlite3.connect(f'file:{path}?mode=ro&immutable=1', uri=True)


class Session:
    def __init__(self, day):
        self.day = day or ''
        self.edited = collections.Counter()
        self.loaded = collections.Counter()
        self.commits = 0

    def tool(self, name, args):
        """Record one tool call; `args` is its input as a JSON string."""
        low = name.lower()
        if low == 'skill' or 'skill' in low and 'use' in low:
            m = re.search(r'"(?:skill|name|id|skill_name)"\s*:\s*"([\w:.-]+)"', args)
            if m:
                self.loaded[m.group(1).split(':')[-1]] += 1
        m = SKILL_PATH.search(args)
        if m and re.search(r'read|cat|view|bash|shell|terminal', low + args[:60].lower()):
            self.loaded[m.group(1)] += 1
        if re.search(r'edit|write|replace|patch', low):
            m = re.search(r'"(?:file_path|filePath|path|target_file)"\s*:\s*"([^"]+)"', args)
            if m:
                for g in ground(m.group(1)):
                    self.edited[g] += 1
        if GIT_COMMIT.search(args):
            self.commits += 1


def claude_sessions():
    for path in glob.glob(f'{CLAUDE}/projects/*/*.jsonl'):
        s = Session(None)
        for line in open(path, errors='replace'):
            if not s.day:
                m = re.search(r'"timestamp":"(\d{4}-\d{2}-\d{2})', line)
                if m:
                    s.day = m.group(1)
            for m in re.finditer(r'<command-name>/?([\w:.-]+)</command-name>', line):
                s.loaded[m.group(1).split(':')[-1]] += 1
            if '"tool_use"' not in line:
                continue
            try:
                msg = json.loads(line).get('message') or {}
            except ValueError:
                continue
            for b in msg.get('content') or [] if isinstance(msg, dict) else []:
                if isinstance(b, dict) and b.get('type') == 'tool_use':
                    s.tool(b.get('name') or '', json.dumps(b.get('input') or {}))
        yield 'claude', s


def grok_sessions():
    for path in glob.glob(f'{GROK}/sessions/*/*/chat_history.jsonl'):
        day = None
        try:
            day = json.load(open(os.path.join(os.path.dirname(path), 'summary.json'))).get('created_at', '')[:10]
        except (OSError, ValueError):
            pass
        s = Session(day)
        for line in open(path, errors='replace'):
            if '"tool_calls"' not in line:
                continue
            try:
                calls = json.loads(line).get('tool_calls') or []
            except ValueError:
                continue
            for c in calls:
                fn = c.get('function') or c
                args = fn.get('arguments') or c.get('arguments') or ''
                s.tool(fn.get('name') or c.get('name') or '', args if isinstance(args, str) else json.dumps(args))
        yield 'grok', s


def opencode_sessions():
    if not os.path.exists(OPENCODE_DB):
        return
    db = ro(OPENCODE_DB)
    sessions = {}
    days = {sid: datetime.date.fromtimestamp(t / 1000).isoformat()
            for sid, t in db.execute('select id, time_created from session_v2')}
    rows = list(db.execute("select session_id, data from session_part where type='tool'"))
    rows += [(sid, d) for sid, d in db.execute("select session_id, data from part where json_extract(data,'$.type')='tool'")]
    for sid, data in rows:
        try:
            o = json.loads(data)
        except ValueError:
            continue
        s = sessions.setdefault(sid, Session(days.get(sid)))
        state = o.get('state') or {}
        s.tool(o.get('name') or o.get('tool') or '', json.dumps(state.get('input') or {}))
    for s in sessions.values():
        yield 'opencode', s


def antigravity_sessions():
    """Steps are stored as protobuf; this reads paths out of the raw bytes, so
    it is a rough count: a SKILL.md path anywhere in a step counts as loaded,
    five or more mentions of a file type count as edited."""
    for path in glob.glob(f'{AGY}/conversations/*.db'):
        try:
            blob = b''.join(r[0] or b'' for r in ro(path).execute('select step_payload from steps'))
        except sqlite3.Error:
            continue
        s = Session(datetime.date.fromtimestamp(os.path.getmtime(path)).isoformat())
        for m in re.findall(rb'/skills/([\w.-]+)/SKILL\.md', blob):
            s.loaded[m.decode()] += 1
        mentions = collections.Counter()
        for m in re.findall(rb'[\w/.-]+\.(?:rs|py|sh|tf|go)\b', blob):
            for g in ground(m.decode(errors='replace')):
                mentions[g] += 1
        for g, n in mentions.items():
            if n >= 5:
                s.edited[g] = n
        if re.search(rb'git( -C \S+)? commit', blob):
            s.commits = 1
        yield 'antigravity', s


def cmd_skills(args):
    rows = collections.defaultdict(lambda: [0, 0])
    for source in (claude_sessions, grok_sessions, opencode_sessions, antigravity_sessions):
        for harness, s in source():
            if args.since and s.day < args.since:
                continue
            for g in s.edited:
                rows[(harness, g)][0] += 1
                rows[(harness, g)][1] += bool(s.loaded[g])
            if s.commits:
                rows[(harness, 'commit')][0] += 1
                rows[(harness, 'commit')][1] += bool(s.loaded['commit'])
    print(f"{'harness':12} {'skill':12} {'sessions':>8} {'loaded':>7} {'share':>6}")
    for (h, g), (n, k) in sorted(rows.items(), key=lambda x: (x[0][0], -x[1][0])):
        print(f'{h:12} {g:12} {n:8d} {k:7d} {100 * k // n:5d}%')
    print('\nAntigravity is a rough reading; see antigravity_sessions().')


AUTO = re.compile(r'^\s*"?\s*(OUTPUT ONLY THE RAW COMMIT MESSAGE|<task>Write a |Reply with the single word|What is \d+\*\d+)')
HANDOFF = re.compile(r'^\s*(#+\s*)?Task\b', re.I)


def typed(text):
    t = text.strip()
    if not t or t.startswith(('/', '!', '@', '[session message')) or AUTO.match(t):
        return False
    if HANDOFF.match(t) and re.search(r'Done when|## Context', t[:3000]):
        return False
    return t.lower() not in {'yo', 'test', 'ok', 'hi', 'hello', 'ping'}


def iso(ms):
    return datetime.datetime.fromtimestamp(ms / 1000).isoformat(timespec='seconds')


def prompts():
    hist = f'{CLAUDE}/history.jsonl'
    if os.path.exists(hist):
        for line in open(hist, errors='replace'):
            try:
                d = json.loads(line)
                yield 'claude', iso(d['timestamp']), d.get('project', ''), d.get('sessionId', ''), d.get('display') or ''
            except (ValueError, KeyError):
                continue
    for path in glob.glob(f'{GROK}/sessions/*/prompt_history.jsonl'):
        project = urllib.parse.unquote(os.path.basename(os.path.dirname(path)))
        for line in open(path, errors='replace'):
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if d.get('is_bash') not in (True, 'true'):
                yield 'grok', (d.get('timestamp') or '')[:19], project, d.get('session_id', ''), d.get('prompt') or ''
    if os.path.exists(OPENCODE_DB):
        db = ro(OPENCODE_DB)
        dirs = {sid: (d, p) for sid, d, p in db.execute('select id, directory, parent_id from session_v2')}
        for sid, t, data in db.execute("select session_id, time_created, data from session_message where type='user'"):
            d, parent = dirs.get(sid, ('', None))
            if parent:
                continue
            try:
                yield 'opencode', iso(t), d, sid, json.loads(data).get('text') or ''
            except ValueError:
                continue
    hist = f'{AGY}/history.jsonl'
    if os.path.exists(hist):
        for line in open(hist, errors='replace'):
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if d.get('type') == 'slash_command':
                continue
            t = d.get('timestamp', 0)
            yield 'antigravity', iso(t if t > 1e11 else t * 1000), d.get('workspace', ''), d.get('conversationId') or '', d.get('display') or ''


def cmd_prompts(args):
    os.makedirs(args.out, exist_ok=True)
    out = os.path.join(args.out, 'prompts.jsonl')
    n = 0
    with open(out, 'w') as f:
        for h, ts, project, sid, text in prompts():
            if (args.since and ts[:10] < args.since) or not typed(text):
                continue
            f.write(json.dumps({'id': n, 'harness': h, 'ts': ts, 'project': project, 'session': sid, 'text': text}) + '\n')
            n += 1
    print(f'{n} prompts written to {out}')


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('skills', help='skill in context when its files were edited, per harness')
    s.add_argument('--since', help='only sessions from this date (YYYY-MM-DD)')
    s.set_defaults(func=cmd_skills)
    s = sub.add_parser('prompts', help='export the prompts the user typed, as JSONL')
    s.add_argument('--out', required=True, help='output directory, outside the repo')
    s.add_argument('--since', help='only prompts from this date (YYYY-MM-DD)')
    s.set_defaults(func=cmd_prompts)
    args = p.parse_args()
    args.func(args)


if __name__ == '__main__':
    sys.exit(main())
