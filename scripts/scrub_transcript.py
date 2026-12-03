"""Scrub a Claude Code stream-json transcript before it is committed.

Keeps every turn the agent took. Drops what describes the machine that ran it rather than the run: the init line's
MCP servers, skills, plugins, agents, slash commands and memory paths, MCP tool names, rate-limit events and
command-list changes.

    python scripts/scrub_transcript.py IN.jsonl OUT.jsonl
"""

import json
import sys

INIT_KEEP = ("type", "subtype", "cwd", "model", "permissionMode", "claude_code_version", "tools")
DROP = {("rate_limit_event", None), ("system", "commands_changed")}


def scrub(line: str) -> str | None:
    d = json.loads(line)
    kind = (d.get("type"), d.get("subtype"))
    if kind in DROP:
        return None
    if kind == ("system", "init"):
        d = {k: d[k] for k in INIT_KEEP if k in d}
        d["tools"] = [t for t in d.get("tools", []) if not t.startswith("mcp__")]
    return json.dumps(d, ensure_ascii=False)


def main(src: str, dst: str) -> None:
    with open(src, encoding="utf-8") as f:
        out = [s for s in (scrub(line) for line in f if line.strip()) if s is not None]
    with open(dst, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
