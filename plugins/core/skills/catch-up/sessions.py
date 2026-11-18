#!/usr/bin/env python3
"""Recent Claude Code and Codex sessions for this project, so either agent can pick up the other's work.

  sessions.py list [N]      -> the N most recent sessions of both agents (default 6)
  sessions.py show <id> [M] -> one session: the last M messages (default 12), files edited, last commands

Session logs are local, undocumented formats that change between versions: unknown records are skipped,
and a tool whose logs exist but yield no messages is reported instead of silently ignored.
"""
import json
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import aiw_config  # noqa: E402

HOME = Path.home()
CLAUDE_DIR = HOME / ".claude" / "projects"
CODEX_DIR = HOME / ".codex" / "sessions"
CODEX_SCAN = 300
CODEX_CMD = re.compile(r'exec_command\(\{\s*"?cmd"?\s*:\s*"((?:[^"\\]|\\.)*)"')
PATCH_FILE = re.compile(r"^\*\*\* (?:Add|Update|Delete) File: (.+)$", re.M)
LIMIT_HIT = re.compile(r"hit your .*limit|usage limit|rate limit", re.I)
SNIPPET = 300


def records(path):
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            try:
                yield json.loads(line)
            except ValueError:
                continue


def short(text, limit=SNIPPET):
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit] + "…"


def related(cwd, root):
    # A session started in a parent or child folder (workspace vs one of its repos) is the same work.
    if not cwd:
        return False
    cwd, root = Path(cwd), Path(root)
    return cwd == root or root in cwd.parents or cwd in root.parents


def readable(text):
    # Tool-injected context (environment, AGENTS.md, slash-command wrappers) is not something the user asked.
    return bool(text) and not text.startswith("<") and not text.startswith("# AGENTS.md instructions")


# --- Claude Code: ~/.claude/projects/<cwd with non-alphanumerics as dashes>/<session>.jsonl

def encode(path):
    return re.sub(r"[^A-Za-z0-9]", "-", str(path))


def claude_cwd(path):
    for rec in records(path):
        if rec.get("cwd"):
            return rec["cwd"]
    return None


def claude_files(root):
    if not CLAUDE_DIR.is_dir():
        return []
    prefixes = {encode(root)} | {encode(p) for p in Path(root).parents}
    folders = [d for d in CLAUDE_DIR.iterdir()
               if d.is_dir() and (d.name in prefixes or d.name.startswith(encode(root) + "-"))]
    # The folder name is a lossy encoding of the cwd, so each candidate is confirmed against the cwd it records.
    return [f for d in folders for f in d.glob("*.jsonl") if related(claude_cwd(f), root)]


def claude_events(path):
    for rec in records(path):
        if rec.get("isSidechain") or rec.get("isMeta") or rec.get("type") not in ("user", "assistant"):
            continue
        content = rec.get("message", {}).get("content")
        if isinstance(content, str):
            content = [{"type": "text", "text": content}]
        for block in content or []:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "text":
                yield "seen", ""
                text = block.get("text", "").strip()
                if readable(text):
                    yield ("user" if rec["type"] == "user" else "agent"), text
            elif block.get("type") == "tool_use":
                args = block.get("input", {})
                if "file_path" in args and block.get("name") in ("Edit", "Write", "NotebookEdit"):
                    yield "edit", args["file_path"]
                elif block.get("name") == "Bash":
                    yield "command", args.get("command", "")


# --- Codex: ~/.codex/sessions/YYYY/MM/DD/rollout-*.jsonl, cwd in the session_meta record

def codex_meta(path):
    for rec in records(path):
        if rec.get("type") == "session_meta":
            return rec.get("payload", {})
    return {}


def codex_files(root):
    if not CODEX_DIR.is_dir():
        return []
    recent = sorted(CODEX_DIR.rglob("rollout-*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)[:CODEX_SCAN]
    found = []
    for path in recent:
        meta = codex_meta(path)
        # Each `codex review` spawns a subagent session in the same folder; it is not the user's work.
        if isinstance(meta.get("source"), dict) and "subagent" in meta["source"]:
            continue
        if related(meta.get("cwd"), root):
            found.append(path)
    return found


def message_text(content):
    if isinstance(content, str):
        return content
    return "\n".join(part.get("text", "") for part in content or [] if isinstance(part, dict))


def codex_events(path):
    legacy, current = [], []
    for rec in records(path):
        payload = rec.get("payload", {})
        if not isinstance(payload, dict):
            continue
        kind = payload.get("type")
        if rec.get("type") == "event_msg" and kind in ("user_message", "agent_message"):
            yield "seen", ""
            legacy.append(("user" if kind == "user_message" else "agent", payload.get("message", "").strip()))
        elif rec.get("type") == "response_item" and kind == "message" and payload.get("role") in ("user", "assistant"):
            yield "seen", ""
            text = message_text(payload.get("content")).strip()
            if readable(text):
                current.append(("user" if payload["role"] == "user" else "agent", text))
        elif kind == "patch_apply_end":
            for file in payload.get("changes", {}):
                yield "edit", file
        elif kind == "custom_tool_call":
            source = payload.get("input", "")
            for raw in CODEX_CMD.findall(source):
                try:
                    yield "command", json.loads(f'"{raw}"')
                except ValueError:
                    yield "command", raw
            for file in PATCH_FILE.findall(source):
                yield "edit", file.strip()
        elif kind == "function_call":
            try:
                args = json.loads(payload.get("arguments") or "{}")
            except ValueError:
                args = {}
            command = args.get("cmd") or args.get("command")
            if command:
                yield "command", command if isinstance(command, str) else " ".join(command)
    # Older Codex versions log both event and response messages; newer ones only the latter.
    yield from (legacy or current)


# --- Shared

def sessions(root):
    found = [("claude", p, claude_events) for p in claude_files(root)]
    found += [("codex", p, codex_events) for p in codex_files(root)]
    return sorted(found, key=lambda s: s[1].stat().st_mtime, reverse=True)


def session_id(path):
    return path.stem.replace("rollout-", "")[-36:]


def when(path):
    return datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y-%m-%d %H:%M")


def talk_of(events):
    return [(k, t) for k, t in events if k in ("user", "agent")]


def cut_by_limit(talk):
    return bool(talk) and talk[-1][0] == "agent" and bool(LIMIT_HIT.search(talk[-1][1]))


def cmd_list(root, limit):
    shown, unreadable = 0, {}
    for agent, path, events in sessions(root):
        all_events = list(events(path))
        talk = talk_of(all_events)
        users = [t for k, t in talk if k == "user"]
        if not any(k == "seen" for k, _ in all_events):
            unreadable[agent] = unreadable.get(agent, 0) + 1
            continue
        if not users:
            continue
        if shown == limit:
            continue
        shown += 1
        flag = "  ⚠ cut by usage limit" if cut_by_limit(talk) else ""
        print(f"[{agent}] {when(path)}  id={session_id(path)}{flag}")
        print(f"   first ask: {short(users[0], 160)}")
        print(f"   last ask:  {short(users[-1], 160)}")
        print(f"   last said: {short(talk[-1][1], 200)}  ({talk[-1][0]})\n")
    if not shown:
        print(f"No readable sessions for {root}.")
    for agent, count in unreadable.items():
        print(f"warning: {count} {agent} session(s) have no readable user message "
              f"(empty, or a log format this script does not know).")


def cmd_show(root, wanted, limit):
    match = [s for s in sessions(root) if session_id(s[1]).startswith(wanted)]
    if not match:
        sys.exit(f"No session starting with {wanted!r} for {root}")
    agent, path, events = match[0]
    all_events = list(events(path))
    talk = talk_of(all_events)
    edits = sorted({t.replace(root + "/", "") for k, t in all_events if k == "edit"})
    commands = [t for k, t in all_events if k == "command"]
    print(f"[{agent}] {when(path)}  {path}")
    if cut_by_limit(talk):
        print("⚠ The session ended on a usage-limit message: its last step may be incomplete.")
    print(f"\n== Last {limit} messages")
    for kind, text in talk[-limit:]:
        print(f"[{kind}] {short(text, 800)}\n")
    print("== Files edited")
    print("\n".join(f"  {f}" for f in edits) or "  (none)")
    print("\n== Last commands")
    print("\n".join(f"  {short(c, 160)}" for c in commands[-10:]) or "  (none)")


def main(argv):
    root = aiw_config.load()["root"]
    if len(argv) >= 2 and argv[0] == "show":
        cmd_show(root, argv[1], int(argv[2]) if len(argv) > 2 else 12)
    elif not argv or argv[0] == "list":
        cmd_list(root, int(argv[1]) if len(argv) > 1 else 6)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
