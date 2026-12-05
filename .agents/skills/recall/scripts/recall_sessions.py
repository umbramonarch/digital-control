#!/usr/bin/env python3
"""Mine recent Antigravity session transcripts for a workspace.

Tries ConversationService/ListConversations first (for project-scoped metadata),
then falls back to scanning local brain/*/transcript.jsonl files filtered by
workspace markers. Stdlib only.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

USER_REQ_RE = re.compile(r"<USER_REQUEST>\s*(.*?)\s*</USER_REQUEST>", re.DOTALL)
WS_RE = re.compile(r"\s+")


def _clean_text(text: str, max_chars: int) -> str:
    m = USER_REQ_RE.search(text)
    if m:
        text = m.group(1)
    compact = WS_RE.sub(" ", text).strip()
    if len(compact) <= max_chars:
        return compact
    return compact[: max(0, max_chars - 1)].rstrip() + "…"


def _parse_iso(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None


def _workspace_markers(workspace: str | None) -> list[str]:
    cwd = Path.cwd().resolve()
    name = (workspace or cwd.name or "4sbb").strip()
    markers = {
        name.lower(),
        str(cwd).lower(),
        cwd.as_posix().lower(),
    }
    return [m for m in markers if m]


def _fetch_via_service(brain_dir: Path) -> tuple[str, list[dict[str, Any]]] | None:
    addr = os.environ.get("ANTIGRAVITY_LS_ADDRESS", "").strip()
    csrf = os.environ.get("ANTIGRAVITY_CSRF_TOKEN", "").strip()
    if not addr or not csrf:
        return None

    payload: dict[str, Any] = {"pageSize": 50, "includeArchived": False}
    proj_id = os.environ.get("ANTIGRAVITY_PROJECT_ID", "").strip()
    if proj_id:
        payload["projectId"] = proj_id

    req = urllib.request.Request(
        f"http://{addr}/product.v1.ConversationService/ListConversations",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Connect-Protocol-Version": "1",
            "x-antigravity-csrf-token": csrf,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=2.0) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError):
        return None

    convs = data.get("conversations")
    if not isinstance(convs, list) or not convs:
        return None

    results: list[dict[str, Any]] = []
    for c in convs:
        cid = c.get("id")
        if not cid:
            continue
        ann = c.get("annotations") or {}
        state = c.get("state") or {}
        meta = c.get("metadata") or {}
        tpath = brain_dir / cid / ".system_generated" / "logs" / "transcript.jsonl"
        results.append(
            {
                "id": cid,
                "title": ann.get("title") or state.get("summary") or "",
                "update_time": state.get("updateTime") or meta.get("createTime") or "",
                "transcript_path": tpath,
            }
        )
    return ("conversation_service", results)


def _scan_filesystem(
    brain_dir: Path, markers: list[str]
) -> tuple[str, list[dict[str, Any]], int]:
    candidates: list[tuple[float, dict[str, Any]]] = []
    denied_dirs = 0
    if not brain_dir.is_dir():
        return ("filesystem_fallback", [], 0)

    try:
        entries = list(brain_dir.iterdir())
    except OSError:
        return ("filesystem_fallback", [], 1)

    for entry in entries:
        if not entry.is_dir():
            continue
        cid = entry.name
        tpath = entry / ".system_generated" / "logs" / "transcript.jsonl"
        try:
            if not tpath.is_file():
                continue
            raw = tpath.read_text(encoding="utf-8", errors="replace")
        except PermissionError:
            denied_dirs += 1
            continue
        except OSError:
            continue
        low = raw.lower()
        if markers and not any(m in low for m in markers):
            continue
        mtime = tpath.stat().st_mtime
        upd = datetime.fromtimestamp(mtime, tz=UTC).isoformat()
        candidates.append(
            (
                mtime,
                {
                    "id": cid,
                    "title": "",
                    "update_time": upd,
                    "transcript_path": tpath,
                },
            )
        )
    candidates.sort(key=lambda x: x[0], reverse=True)
    return ("filesystem_fallback", [c for _, c in candidates], denied_dirs)


def _extract_turns(
    tpath: Path, topic: str | None, max_chars: int
) -> dict[str, Any] | None:
    if not tpath.is_file():
        return None
    user_msgs: list[str] = []
    assistant_msgs: list[str] = []
    topic_hits: list[str] = []
    first_ts: str | None = None
    last_ts: str | None = None
    topic_low = topic.lower() if topic else None

    try:
        lines = tpath.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None

    for line in lines:
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue

        ts = row.get("created_at")
        if isinstance(ts, str) and ts:
            if first_ts is None:
                first_ts = ts
            last_ts = ts

        rtype = row.get("type")
        content = row.get("content")
        if not isinstance(content, str) or not content.strip():
            continue

        if rtype == "USER_INPUT":
            cleaned = _clean_text(content, max_chars)
            if cleaned:
                user_msgs.append(cleaned)
                if topic_low and topic_low in content.lower() and len(topic_hits) < 3:
                    topic_hits.append(f"[user] {cleaned}")
        elif rtype == "PLANNER_RESPONSE":
            cleaned = _clean_text(content, max_chars)
            if cleaned:
                assistant_msgs.append(cleaned)
                if topic_low and topic_low in content.lower() and len(topic_hits) < 3:
                    topic_hits.append(f"[assistant] {cleaned}")

    if not user_msgs and not assistant_msgs:
        return None

    return {
        "first_ts": first_ts or "",
        "last_ts": last_ts or "",
        "user_turns": len(user_msgs),
        "assistant_turns": len(assistant_msgs),
        "first_request": user_msgs[0] if user_msgs else "",
        "last_request": user_msgs[-1] if user_msgs else "",
        "last_reply": assistant_msgs[-1] if assistant_msgs else "",
        "topic_hits": topic_hits,
    }


def collect_sessions(args: argparse.Namespace) -> dict[str, Any]:
    brain_dir = Path(args.brain_dir).expanduser().resolve()
    markers = _workspace_markers(args.workspace)
    self_id = os.environ.get("ANTIGRAVITY_CONVERSATION_ID", "").strip()

    svc = _fetch_via_service(brain_dir)
    denied_dirs = 0
    if svc is not None:
        mode, candidates = svc
    else:
        mode, candidates, denied_dirs = _scan_filesystem(brain_dir, markers)

    cutoff = (
        datetime.now(UTC) - timedelta(days=args.days)
        if args.days > 0
        else None
    )
    topic_low = args.topic.lower() if args.topic else None
    sessions: list[dict[str, Any]] = []

    for item in candidates:
        cid = item["id"]
        if not args.include_self and self_id and cid == self_id:
            continue

        parsed = _extract_turns(item["transcript_path"], args.topic, args.max_chars)
        if parsed is None:
            continue

        eff_ts = parsed["last_ts"] or item["update_time"] or parsed["first_ts"]
        dt = _parse_iso(eff_ts)
        if cutoff is not None and dt is not None and dt < cutoff:
            continue

        title = item["title"] or ""
        if topic_low:
            in_title = topic_low in title.lower()
            if not in_title and not parsed["topic_hits"]:
                continue

        sessions.append(
            {
                "id": cid,
                "title": title,
                "updated": eff_ts,
                "user_turns": parsed["user_turns"],
                "assistant_turns": parsed["assistant_turns"],
                "first_request": parsed["first_request"],
                "last_request": parsed["last_request"],
                "last_reply": parsed["last_reply"],
                "topic_hits": parsed["topic_hits"],
                "transcript_path": str(item["transcript_path"]),
            }
        )
        if len(sessions) >= args.limit:
            break

    return {
        "mode": mode,
        "workspace": args.workspace or Path.cwd().name,
        "days": args.days,
        "topic": args.topic or "",
        "denied_dirs": denied_dirs,
        "matched_count": len(sessions),
        "sessions": sessions,
    }


def _print_text(report: dict[str, Any]) -> None:
    print(
        f"recall_sessions  mode={report['mode']}  workspace={report['workspace']}  "
        f"days={report['days']}  topic={report['topic'] or '*'}  "
        f"matched={report['matched_count']}"
    )
    if not report["sessions"]:
        print("  (no matching past sessions found)")
        if report.get("denied_dirs", 0) > 0:
            print(
                f"  note: sandbox denied read access to {report['denied_dirs']} "
                "sibling session folders (rerun outside the sandbox to inspect past sessions)"
            )
        return

    for idx, s in enumerate(report["sessions"], 1):
        print(f"\n[{idx}] {s['id']}  updated={s['updated']}  turns={s['user_turns']}u/{s['assistant_turns']}a")
        if s["title"]:
            print(f"    title        : {s['title']}")
        print(f"    first_req    : {s['first_request']}")
        if s["last_request"] != s["first_request"]:
            print(f"    last_req     : {s['last_request']}")
        if s["last_reply"]:
            print(f"    last_reply   : {s['last_reply']}")
        for hit in s["topic_hits"]:
            print(f"    topic_hit    : {hit}")
        print(f"    transcript   : {s['transcript_path']}")


def main(argv: list[str] | None = None) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(
        description="Mine recent Antigravity session transcripts for workspace recall."
    )
    parser.add_argument("--days", type=int, default=7, help="Lookback window in days (0 = all)")
    parser.add_argument("--topic", default="", help="Optional case-insensitive topic filter")
    parser.add_argument("--limit", type=int, default=8, help="Max sessions to display")
    parser.add_argument("--max-chars", type=int, default=320, help="Max excerpt chars per turn")
    parser.add_argument("--workspace", default="", help="Workspace folder name override")
    parser.add_argument(
        "--brain-dir",
        default=str(Path.home() / ".gemini" / "antigravity" / "brain"),
        help="Path to Antigravity brain directory",
    )
    parser.add_argument("--include-self", action="store_true", help="Include current session ID")
    parser.add_argument("--json", action="store_true", help="Emit JSON instead of plain text")

    args = parser.parse_args(argv)
    report = collect_sessions(args)
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        _print_text(report)


if __name__ == "__main__":
    main()
