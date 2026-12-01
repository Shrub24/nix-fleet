"""Notify about an update attempt or a subsequent acceptance event."""

import argparse
import json
import os
import sys
import urllib.request
from pathlib import Path


def acceptance(kind, payload, branch, base):
    pr = payload.get("pullRequest") or {}
    if pr.get("headRef") != branch or pr.get("baseRef") != base or pr.get("isFork"):
        return None
    link = pr["url"]
    if kind == "merged":
        if not pr.get("merged"):
            return None
        return ("info", "Update merged", link)

    build = payload.get("build") or {}
    if build.get("rev") != pr.get("headRev") or pr.get("merged"):
        return None
    if kind == "blocked":
        failed = ", ".join(build.get("failedAttrs") or [])
        detail = f"\nFailed: {failed}" if failed else ""
        return ("warning", "Update blocked by checks", f"{link}\n{build['url']}{detail}")
    return ("info", "Update checks recovered", f"{link}\n{build['url']}")


def changes(repo, number, token):
    request = urllib.request.Request(f"https://api.github.com/repos/{repo}/pulls/{number}")
    request.add_header("Accept", "application/vnd.github+json")
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.load(response).get("body") or ""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("port", type=int)
    parser.add_argument("topic")
    parser.add_argument("repo")
    sub = parser.add_subparsers(dest="phase", required=True)
    refresh = sub.add_parser("refresh")
    refresh.add_argument("title")
    refresh.add_argument("detail")
    event = sub.add_parser("event")
    event.add_argument("kind", choices=["blocked", "recovered", "merged"])
    event.add_argument("branch")
    event.add_argument("base")
    args = parser.parse_args()

    if args.phase == "refresh":
        severity, title = "warning", args.title
        detail = args.detail
    else:
        payload = json.loads(Path(os.environ["NIXBOT_EVENT_JSON"]).read_text())
        notice = acceptance(args.kind, payload, args.branch, args.base)
        if notice is None:
            return
        severity, title, detail = notice
        if args.kind == "merged":
            secrets = json.loads(Path(os.environ["HERCULES_CI_SECRETS_JSON"]).read_text())
            try:
                body = changes(args.repo, payload["pullRequest"]["number"], secrets["forge"]["data"]["token"])
                if body:
                    detail += f"\n\n{body}"
            except (OSError, ValueError) as error:
                print(f"package-updates: could not read merged PR changelog: {error}", file=sys.stderr)

    body = {"severity": severity, "title": f"{args.repo}: {title}", "message": detail[:3000]}
    if args.topic:
        body["topic"] = args.topic
    request = urllib.request.Request(
        f"http://127.0.0.1:{args.port}/notify",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=10):
        pass


if __name__ == "__main__":
    main()
