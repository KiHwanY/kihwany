"""README의 RECENT-REPOS 구간을 최근 push된 공개 레포 목록으로 갱신한다.

제외 규칙
- 프로필 레포 자신, fork, archived 레포
- 설명에 EXCLUDE_KEYWORDS 중 하나가 들어간 레포 (강의 실습 레포)
- EXCLUDE_NAMES 에 적힌 레포
- 토픽에 `profile-hide` 가 붙은 레포 (앞으로 숨기고 싶은 레포는 이 토픽만 달면 된다)
"""
import html
import json
import os
import re
import urllib.request

USER = "KiHwanY"
MAX_REPOS = 5
EXCLUDE_NAMES = {"kihwany", "til", "jil"}
EXCLUDE_KEYWORDS = ("김영한",)
HIDE_TOPIC = "profile-hide"
README = "README.md"
START, END = "<!-- RECENT-REPOS:START -->", "<!-- RECENT-REPOS:END -->"


def fetch_repos():
    req = urllib.request.Request(
        f"https://api.github.com/users/{USER}/repos?per_page=100&sort=pushed&type=owner",
        headers={"Accept": "application/vnd.github+json"},
    )
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req) as res:
        return json.load(res)


def visible(repo):
    desc = repo.get("description") or ""
    return not (
        repo["fork"]
        or repo["archived"]
        or repo["name"].lower() in EXCLUDE_NAMES
        or any(k in desc for k in EXCLUDE_KEYWORDS)
        or HIDE_TOPIC in repo.get("topics", [])
    )


def render(repos):
    # 마크다운 표는 좁은 열에서 날짜·레포 이름이 중간에 끊겨서 HTML 표 + nowrap 을 쓴다.
    rows = ["<table>", "  <tr><th>Repository</th><th>설명</th><th>Language</th><th>Last push</th></tr>"]
    for r in repos:
        desc = html.escape((r.get("description") or "-").strip())
        rows.append(
            "  <tr>"
            f'<td nowrap><a href="{r["html_url"]}">{html.escape(r["name"])}</a></td>'
            f"<td>{desc}</td>"
            f'<td nowrap>{html.escape(r.get("language") or "-")}</td>'
            f'<td nowrap>{r["pushed_at"][:10]}</td>'
            "</tr>"
        )
    rows.append("</table>")
    return "\n".join(rows)


def main():
    repos = [r for r in fetch_repos() if visible(r)][:MAX_REPOS]
    with open(README, encoding="utf-8") as f:
        text = f.read()
    pattern = re.compile(re.escape(START) + r".*?" + re.escape(END), re.S)
    new_text = pattern.sub(lambda _: f"{START}\n{render(repos)}\n{END}", text)
    if new_text != text:
        with open(README, "w", encoding="utf-8") as f:
            f.write(new_text)
        print("README updated")
    else:
        print("No changes")


if __name__ == "__main__":
    main()
