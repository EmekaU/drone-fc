#!/usr/bin/env python3
# UserPromptSubmit hook: appends a timestamped record of each prompt to
# study-log.jsonl and injects the current local time into Claude's context.
import json, sys, datetime

try:
    data = json.load(sys.stdin)
except Exception:
    data = {}

now = datetime.datetime.now().astimezone()
prompt = (data.get("prompt") or "").strip()
preview = " ".join(prompt.split())

rec = {
    "ts": now.isoformat(timespec="seconds"),
    "date": now.strftime("%Y-%m-%d"),
    "time": now.strftime("%H:%M"),
    "day": now.strftime("%a"),
    "words": len(prompt.split()),
    "prompt_preview": preview[:110] + ("..." if len(preview) > 110 else ""),
    "session": (data.get("session_id") or "")[:8],
}

try:
    with open("/Users/umeozoemeka/Desktop/projects/drone/study-log.jsonl", "a") as f:
        f.write(json.dumps(rec) + "\n")
except Exception:
    pass

print(json.dumps({
    "suppressOutput": True,
    "hookSpecificOutput": {
        "hookEventName": "UserPromptSubmit",
        "additionalContext": "Current local time: " + now.strftime("%A %Y-%m-%d %H:%M %Z"),
    },
}))
