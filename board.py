"""Rebuilds board.json from the open "check:" issues. Run by GitHub Actions."""
import datetime, json, os, re, urllib.error, urllib.request

API = "https://api.github.com"


def get(path):
    req = urllib.request.Request(API + path, headers={
        "Accept": "application/vnd.github+json",
        "Authorization": "Bearer " + os.environ["GITHUB_TOKEN"],
        "User-Agent": "notmerged-board"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def main():
    repo = os.environ["GITHUB_REPOSITORY"]
    old = json.load(open("board.json")) if os.path.exists("board.json") else {"items": []}
    before = {x["key"]: x for x in old["items"]}
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M")
    items = {}
    # newest first, so the latest submission of a link wins
    for issue in get(f"/repos/{repo}/issues?state=open&per_page=100"):
        if "pull_request" in issue:
            continue
        m = re.match(r"\s*check:\s*(?:https://github\.com/)?([\w-]+/[\w.-]+)/pull/(\d{1,7})\s*$", issue["title"], re.I)
        if not m:
            continue
        name, number = m.group(1), int(m.group(2))
        key = f"{name}/{number}".lower()
        if key in items:
            continue
        try:
            pr = get(f"/repos/{name}/pulls/{number}")
        except urllib.error.HTTPError as e:
            if e.code != 404 and key in before:
                items[key] = before[key]
            continue
        ca = re.search(r"CA:[ \t]*([1-9A-HJ-NP-Za-km-z]{32,44})\b", issue.get("body") or "")
        ca = ca.group(1) if ca else ""
        if pr["merged"]:
            line = f'Accepted into branch "{pr["base"]["ref"]}".'
        elif pr["state"] == "open":
            line = "Still open."
        else:
            line = "Closed without being accepted."
        entry = {"key": key, "repo": pr["base"]["repo"]["full_name"], "number": number,
                 "title": pr["title"][:140], "author": pr["user"]["login"],
                 "merged": pr["merged"], "line": line, "ca": ca,
                 "ca_in_pr": bool(ca) and ca in (pr["title"] + " " + (pr.get("body") or "")),
                 "checked": now}
        prev = before.get(key)
        if prev and {**prev, "checked": now} == entry:
            entry = prev
        items[key] = entry
    with open("board.json", "w") as f:
        json.dump({"items": list(items.values())}, f, indent=1)


if __name__ == "__main__":
    main()
