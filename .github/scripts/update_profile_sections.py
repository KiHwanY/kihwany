"""README의 자동 갱신 구간 두 곳을 GitHub API와 블로그 RSS로 다시 그린다.

FEATURED (대표 프로젝트)
- 토픽에 `featured` 가 달린 공개 레포만 넣는다. 떼면 빠진다.
- 설명: 레포 About 설명을 short_desc() 로 줄인 것. Stack: 토픽 중 STACK_NAMES 에 있는 것(없으면 레포 언어).
- 구축기 링크는 다음 순서로 정한다.
  1. 레포 About의 Website 칸이 블로그 주소면 그 주소
  2. 블로그 RSS 글 본문에 그 레포 링크(github.com/KiHwanY/<레포>)가 있으면 그 글
     (여러 글이면 가장 먼저 쓴 글)
  3. 전에 찾아서 README에 적혀 있던 링크 (RSS에는 최근 10개 글만 나와서 기억해 둔다)
  4. 없으면 `-`. 다음 실행 때 다시 찾는다.
- 순서는 README에 이미 있던 순서를 지키고, 새로 들어온 레포는 최근 push 순으로 뒤에 붙는다.

RECENT (최근 업데이트)
- 최근 push 순 공개 레포 5개. 프로필 레포, fork, archived, 강의 실습 레포, TIL·JIL,
  `profile-hide` 토픽이 달린 레포는 뺀다.

마크다운 표는 좁은 열에서 이름·날짜가 중간에 끊겨서 HTML 표 + nowrap 을 쓴다.
"""
import email.utils
import html
import json
import os
import re
import time
import urllib.request
import xml.etree.ElementTree as ET

USER = "KiHwanY"
BLOG = "https://drg2524.tistory.com"
README = "README.md"

MAX_RECENT = 5
EXCLUDE_NAMES = {"kihwany", "til", "jil"}
EXCLUDE_KEYWORDS = ("김영한",)
HIDE_TOPIC = "profile-hide"
FEATURED_TOPIC = "featured"

STACK_NAMES = {
    "python": "Python", "java": "Java", "javascript": "JavaScript", "typescript": "TypeScript",
    "html": "HTML", "nextjs": "Next.js", "spring-boot": "Spring Boot", "spring": "Spring",
    "claude": "Claude", "langchain": "LangChain", "langgraph": "LangGraph", "rag": "RAG",
    "pgvector": "pgvector", "postgresql": "PostgreSQL", "kubernetes": "Kubernetes",
    "google-apps-script": "Apps Script", "kakao-api": "Kakao API",
    "go": "Go", "htmx": "HTMX", "docker": "Docker", "flutter": "Flutter", "dart": "Dart", "sqlite": "SQLite",
    "polars": "Polars", "duckdb": "DuckDB", "dbt": "dbt",
}


def get(url, accept="application/vnd.github+json", auth=False):
    req = urllib.request.Request(url, headers={"Accept": accept, "User-Agent": "profile-readme-bot"})
    token = os.environ.get("GITHUB_TOKEN")
    if auth and token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=60) as res:
        return res.read()


def fetch_repos():
    url = f"https://api.github.com/users/{USER}/repos?per_page=100&sort=pushed&type=owner"
    return [r for r in json.loads(get(url, auth=True)) if not r["fork"] and not r["archived"]]


def blog_posts_by_repo():
    """RSS 글 본문에 나오는 레포 이름 -> 그 레포를 언급한 가장 오래된 글 주소."""
    root = None
    for attempt in range(1, 4):  # 티스토리가 가끔 늦게 응답해서 세 번까지 다시 시도한다
        try:
            root = ET.fromstring(get(f"{BLOG}/rss", accept="text/xml"))
            break
        except Exception as e:
            print(f"RSS 읽기 실패 ({attempt}/3): {e}")
            time.sleep(10)
    if root is None:  # 그래도 안 되면 README에 기억해 둔 링크로 계속한다
        return {}
    found = {}
    for item in root.iter("item"):
        when = email.utils.parsedate_to_datetime(item.findtext("pubDate"))
        body = item.findtext("description") or ""
        for name in set(re.findall(rf"github\.com/{USER}/([A-Za-z0-9_.-]+)", body, re.I)):
            name = name.lower().removesuffix(".git")
            if name not in found or when < found[name][0]:
                found[name] = (when, item.findtext("link"))
    return {k: v[1] for k, v in found.items()}


def section(text, name):
    m = re.search(rf"<!-- {name}:START -->(.*?)<!-- {name}:END -->", text, re.S)
    return m.group(1) if m else ""


def replace_section(text, name, body):
    pattern = re.compile(rf"<!-- {name}:START -->.*?<!-- {name}:END -->", re.S)
    return pattern.sub(lambda _: f"<!-- {name}:START -->\n{body}\n<!-- {name}:END -->", text)


def link(url, label):
    return f'<a href="{html.escape(url)}">{html.escape(label)}</a>'


def short_desc(desc):
    """Featured 표용 짧은 설명. 레포 About 설명은 그대로 두고 표에서만 줄인다.
    - 괄호 안 부연 설명을 뺀다: "… 에이전트 (대전 지역 특화, …)" -> "… 에이전트"
    - Stack 열과 겹치는 앞쪽 기술 이름을 뺀다: "RAG, LangChain, LangGraph로 만든 리뷰어" -> "리뷰어",
      "Claude 기반 리서치 에이전트" -> "리서치 에이전트"
    - 여러 문장이면 첫 문장만 쓴다
    """
    desc = re.sub(r"\s*\([^)]*\)", "", desc).strip()
    desc = re.sub(r"^[A-Za-z0-9 .,+·/-]+(?:로 만든|으로 만든|기반의?)\s+", "", desc).strip()
    desc = re.split(r"\.\s+", desc)[0].rstrip(".")
    return desc or "-"


def render_featured(repos, old):
    old_order = [n.lower() for n in re.findall(rf'github\.com/{USER}/([^"]+)"', old)]
    old_blog = {}
    for row in old.split("</tr>"):  # 행마다 따로 본다. 구축기가 `-`인 레포가 아래 행의 링크를 가져가지 않게 한다
        m = re.search(rf'github\.com/{USER}/([^"]+)".*?<a href="({re.escape(BLOG)}/[^"]+)"', row, re.S)
        if m:
            old_blog[m.group(1).lower()] = m.group(2)
    posts = blog_posts_by_repo()
    picked = [r for r in repos if FEATURED_TOPIC in r.get("topics", [])]
    picked.sort(key=lambda r: old_order.index(r["name"].lower()) if r["name"].lower() in old_order else len(old_order))

    rows = ["<table>", "  <tr><th>Project</th><th>설명</th><th>Stack</th><th>구축기</th></tr>"]
    for r in picked:
        key = r["name"].lower()
        homepage = r.get("homepage") or ""
        blog = homepage if homepage.startswith(BLOG) else posts.get(key) or old_blog.get(key)
        topics = r.get("topics", [])
        stack = [name for t, name in STACK_NAMES.items() if t in topics] or [r.get("language") or "-"]
        rows += [
            "  <tr>",
            f'    <td nowrap>{link(r["html_url"], r["name"])}</td>',
            f'    <td>{html.escape(short_desc(r.get("description") or ""))}</td>',
            f'    <td nowrap>{" · ".join(stack)}</td>',
            f'    <td nowrap>{link(blog, "📝 블로그") if blog else "-"}</td>',
            "  </tr>",
        ]
    rows.append("</table>")
    return "\n".join(rows)


def recent_visible(repo):
    desc = repo.get("description") or ""
    return not (
        repo["name"].lower() in EXCLUDE_NAMES
        or any(k in desc for k in EXCLUDE_KEYWORDS)
        or HIDE_TOPIC in repo.get("topics", [])
    )


def render_recent(repos):
    rows = ["<table>", "  <tr><th>Repository</th><th>설명</th><th>Language</th><th>Last push</th></tr>"]
    for r in [r for r in repos if recent_visible(r)][:MAX_RECENT]:
        rows.append(
            "  <tr>"
            f'<td nowrap>{link(r["html_url"], r["name"])}</td>'
            f'<td>{html.escape((r.get("description") or "-").strip())}</td>'
            f'<td nowrap>{html.escape(r.get("language") or "-")}</td>'
            f'<td nowrap>{r["pushed_at"][:10]}</td>'
            "</tr>"
        )
    rows.append("</table>")
    return "\n".join(rows)


def main():
    repos = fetch_repos()
    with open(README, encoding="utf-8") as f:
        text = f.read()
    new_text = replace_section(text, "FEATURED", render_featured(repos, section(text, "FEATURED")))
    new_text = replace_section(new_text, "RECENT-REPOS", render_recent(repos))
    if new_text != text:
        with open(README, "w", encoding="utf-8") as f:
            f.write(new_text)
        print("README updated")
    else:
        print("No changes")


if __name__ == "__main__":
    main()
