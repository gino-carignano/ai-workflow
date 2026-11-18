#!/usr/bin/env python3
import datetime
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import aiw_config  # noqa: E402

TODO_STATUSES = ("TO DO", "TODO", "BACKLOG")


def gh(*args):
    out = subprocess.run(["gh", *args], capture_output=True, text=True)
    if out.returncode != 0:
        return None
    return json.loads(out.stdout) if out.stdout.strip() else None


def week_bounds(arg):
    today = datetime.date.today()
    start = datetime.date.fromisoformat(arg) if arg else today - datetime.timedelta(days=today.weekday())
    return start, today


class Week:
    def __init__(self, config):
        self.owner = config["github"]["owner"]
        self.repos = config["github"]["repos"]
        self.story_repo = config["github"].get("storyRepo")
        self.config = config
        self._issues = {}

    def issue(self, repo, n):
        key = (repo, n)
        if key not in self._issues:
            data = gh("issue", "view", str(n), "-R", f"{self.owner}/{repo}",
                      "--json", "number,title,state,projectItems")
            if data:
                statuses = [p.get("status", {}).get("name") for p in data.get("projectItems", [])]
                data = {"repo": repo, "number": data["number"], "title": data["title"],
                        "state": data["state"], "status": next((s for s in statuses if s), None)}
            self._issues[key] = data
        return self._issues[key]

    def parent_of(self, repo, n):
        data = gh("api", f"repos/{self.owner}/{repo}/issues/{n}/parent")
        if not data:
            return None
        return data["repository_url"].rsplit("/", 1)[-1], data["number"]

    def collect(self, since):
        stories, untracked = {}, []
        for repo in self.repos:
            prs = gh("pr", "list", "-R", f"{self.owner}/{repo}", "--author", "@me", "--state", "all",
                     "--search", f"updated:>={since}", "--limit", "100",
                     "--json", "number,title,state,createdAt,mergedAt,headRefName") or []
            for pr in prs:
                if pr["state"] == "CLOSED" and not pr["mergedAt"]:
                    continue
                entry = {"repo": repo, "number": pr["number"], "title": pr["title"],
                         "state": pr["state"], "branch": pr["headRefName"],
                         "created": pr["createdAt"][:10], "merged": (pr["mergedAt"] or "")[:10]}
                if entry["merged"] and entry["merged"] < since:
                    continue
                task = aiw_config.issue_of_branch(self.config, repo, pr["headRefName"])
                if not task:
                    untracked.append(entry)
                    continue
                story = self.parent_of(*task) or task
                node = stories.setdefault(story, {"story": self.issue(*story), "tasks": {}, "prs": []})
                if story != task:
                    node["tasks"][f"{task[0]}#{task[1]}"] = self.issue(*task)
                node["prs"].append(entry)
        return stories, untracked

    def next_up(self, stories):
        found = []
        for repo in ([self.story_repo] if self.story_repo else self.repos):
            assigned = gh("issue", "list", "-R", f"{self.owner}/{repo}", "--assignee", "@me",
                          "--state", "open", "--limit", "100", "--json", "number") or []
            for a in assigned:
                key = (repo, a["number"])
                if key in stories or self.parent_of(*key):
                    continue
                info = self.issue(*key)
                if info and (info["status"] or "").upper() in TODO_STATUSES:
                    found.append(info)
        return found


def main():
    config = aiw_config.load()
    if not config["github"].get("owner"):
        sys.exit(f"No GitHub owner for {config['root']}: add ai-workflow.json or a GitHub origin remote.")
    start, end = week_bounds(sys.argv[1] if len(sys.argv) > 1 else None)
    since = start.isoformat()
    week = Week(config)
    stories, untracked = week.collect(since)
    print(json.dumps({
        "week": {"from": since, "to": end.isoformat()},
        "storyRepo": week.story_repo,
        "stories": list(stories.values()),
        "untracked_prs": untracked,
        "next_up": week.next_up(stories),
    }, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
