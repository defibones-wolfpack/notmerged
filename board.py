"""Rebuilds board.json from the open "check:" issues. Run by GitHub Actions."""
import datetime, json, os, re, urllib.error, urllib.request

API = "https://api.github.com"


def get(path, body=None):
    data = json.dumps(body).encode() if body else None
    req = urllib.request.Request(API + path, data=data, headers={
        "Accept": "application/vnd.github+json",
        "Authorization": "Bearer " + os.environ["GITHUB_TOKEN"],
        "User-Agent": "notmerged-board"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


QUERY = """query($o:String!,$r:String!){repository(owner:$o,name:$r){
issues(first:100,states:OPEN,orderBy:{field:CREATED_AT,direction:DESC}){nodes{
title body lastEditedAt labels(first:20){nodes{name}}
timelineItems(last:50,itemTypes:[LABELED_EVENT,RENAMED_TITLE_EVENT]){nodes{
__typename ... on LabeledEvent{createdAt label{name}} ... on RenamedTitleEvent{createdAt}}}}}}}"""


def open_issues(repo):
    owner, name = repo.split("/")
    data = get("/graphql", {"query": QUERY, "variables": {"o": owner, "r": name}})
    return data["data"]["repository"]["issues"]["nodes"]


def approved(issue):
    """The label counts only if it was added after the last edit of the text or title."""
    if "approved" not in [x["name"] for x in issue["labels"]["nodes"]]:
        return False
    events = issue["timelineItems"]["nodes"]
    given = max((e["createdAt"] for e in events
                 if e["__typename"] == "LabeledEvent" and e["label"]["name"] == "approved"), default="")
    changed = [e["createdAt"] for e in events if e["__typename"] == "RenamedTitleEvent"]
    changed.append(issue["lastEditedAt"] or "")
    return given > max(changed)


def add_coin(entry, ca):
    if ca and all(c["ca"] != ca for c in entry["coins"]):
        entry["coins"].append({"ca": ca, "in_pr": ca in entry.get("text", "")})


def main():
    repo = os.environ["GITHUB_REPOSITORY"]
    old = json.load(open("board.json")) if os.path.exists("board.json") else {"items": []}
    before = {x["key"]: x for x in old["items"]}
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M")
    items = {}
    # newest first, so the latest submission of a link wins
    for issue in open_issues(repo):
        m = re.match(r"\s*check:\s*(?:https://github\.com/)?([\w-]+/[\w.-]+)/pull/(\d{1,7})\s*$", issue["title"], re.I)
        if not m:
            continue
        name, number = m.group(1), int(m.group(2))
        key = f"{name}/{number}".lower()
        ca = re.search(r"CA:[ \t]*([1-9A-HJ-NP-Za-km-z]{32,44})\b", issue.get("body") or "")
        ca = ca.group(1) if ca and approved(issue) else ""
        if key in items:
            add_coin(items[key], ca)
            continue
        try:
            pr = get(f"/repos/{name}/pulls/{number}")
        except urllib.error.HTTPError as e:
            if e.code != 404 and key in before:
                items[key] = {**before[key], "coins": []}
                add_coin(items[key], ca)
            continue
        if pr["merged"]:
            line = f'Accepted into branch "{pr["base"]["ref"]}".'
        elif pr["state"] == "open":
            line = "Still open."
        else:
            line = "Closed without being accepted."
        entry = {"key": key, "repo": pr["base"]["repo"]["full_name"], "number": number,
                 "title": pr["title"][:140], "author": pr["user"]["login"],
                 "merged": pr["merged"], "line": line, "coins": [],
                 "text": pr["title"] + " " + (pr.get("body") or ""),
                 "checked": now}
        add_coin(entry, ca)
        items[key] = entry
    for key, entry in items.items():
        entry.pop("text", None)
        prev = before.get(key)
        if prev and {**prev, "checked": entry["checked"]} == {**entry, "checked": entry["checked"]}:
            items[key] = prev
    with open("board.json", "w") as f:
        json.dump({"items": list(items.values())}, f, indent=1)


if __name__ == "__main__":
    main()
