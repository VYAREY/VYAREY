"""Generate the public status strip for VYAREY. Python 3.11+, no packages."""
import json
import os
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from xml.sax.saxutils import escape

USER = os.getenv("GITHUB_REPOSITORY_OWNER", "VYAREY")
OWNER_ID = 115151211
PROFILE_ID = int(os.getenv("GITHUB_REPOSITORY_ID", "1123279258"))
OUTPUT = Path(__file__).with_name("terminal.svg")
API = "https://api.github.com"
PAGE_SIZE = 100


def repositories(private=False):
    """Use separate credentials. Never use an API-supplied URL for pagination."""
    if private:
        endpoint = "/user/repos"
        params = {"visibility": "private", "affiliation": "owner"}
        token = os.environ["PROFILE_READ_TOKEN"]
    else:
        endpoint = f"/users/{USER}/repos"
        params = {"type": "owner"}
        token = os.getenv("GITHUB_TOKEN")

    headers = {"Accept": "application/vnd.github+json",
               "X-GitHub-Api-Version": "2026-03-10", "User-Agent": "VYAREY-profile"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    page = 1
    while True:
        query = urlencode(dict(params, per_page=PAGE_SIZE, page=page))
        request = Request(f"{API}{endpoint}?{query}", headers=headers)
        with urlopen(request, timeout=20) as response:
            batch = json.load(response)
        if not isinstance(batch, list):
            raise ValueError("Unexpected repository list")
        yield from batch
        if len(batch) < PAGE_SIZE:
            return
        page += 1


@dataclass(frozen=True)
class Summary:
    count: int
    pushed: datetime | None
    project: str


def summarize(rows, private=False):
    """Keep only the count and latest push. Private names never reach the renderer."""
    seen = set()
    latest = None
    project = ""
    for row in rows:
        if row["owner"]["id"] != OWNER_ID:
            continue
        if row["private"] is not private:
            continue
        visibility = row.get("visibility")
        if visibility is not None and visibility != ("private" if private else "public"):
            continue
        if row["id"] in seen:
            continue
        seen.add(row["id"])
        if row["id"] == PROFILE_ID or (not private and row["name"].casefold() == USER.casefold()):
            continue  # Don't report profile auto-commits as work.
        if not row.get("pushed_at"):
            continue
        pushed = datetime.fromisoformat(row["pushed_at"]).astimezone(timezone.utc)
        if latest is None or pushed > latest:
            latest = pushed
            project = "Private repo" if private else row["name"]
    return Summary(len(seen), latest, project)


def render(public, private=None):
    latest = public
    if private and private.pushed and (not public.pushed or private.pushed > public.pushed):
        latest = private
    date = latest.pushed.strftime("%d %b %Y").upper() if latest.pushed else "—"
    name = latest.project or "—"
    if not re.fullmatch(r"[a-zA-Z0-9._-]+|Private repo|—", name):
        name = "Public repo"
    scope = "LAST PUSH" if private else "LAST PUBLIC PUSH"

    def short(limit):
        return escape(name if len(name) <= limit else name[:limit - 1] + "…")

    def field(x, label, value, color="#e9edf0"):
        return (f'<text x="{x}" y="41" class="label">{label}</text>'
                f'<text x="{x}" y="80" fill="{color}">{value}</text>')

    private_field = private_mobile = ""
    if private:
        private_field = field(256, "PRIVATE", private.count, "#9cb9ff")
        private_mobile = f'<text x="35" y="98">{private.count} PRIVATE</text>'
    repos = field(111, "PUBLIC" if private else "PUBLIC REPOS", public.count, "#9cb9ff")
    private_note = f", {private.count} private" if private else ""
    public_label = "repository" if public.count == 1 else "repositories"
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1086" height="116" viewBox="0 0 1086 116" role="img" aria-labelledby="status">
<title id="status">{public.count} public {public_label}{private_note}. {scope} · {escape(name)} · {date} UTC</title>
<style>
  text {{font: bold 29px 'SFMono-Regular',Consolas,'Liberation Mono',monospace}}
  .label {{fill:#aebac7;font-size:17px;font-weight:normal;letter-spacing:2px}}
  .small {{display:none;fill:#e9edf0}}
  .small text {{font-size:37px}}
  .small .label {{font-size:32px;letter-spacing:1px}}
  @media(max-width:680px) {{.large {{display:none}} .small {{display:inline}}}}
</style>
<path d="M0 0H1086V116H0Z" fill="#14191f"/>
<path d="M0 1H1086" stroke="#48515b" stroke-width="2"/>
<g class="large">
 <path d="M44 72V55m11 17V45m11 27V61m11 11V51" stroke="#9cb9ff" stroke-width="2.6"/>
 <path d="M384 27v62M787 27v62" stroke="#3e4853" stroke-width="1.5"/>
 {repos}{private_field}
 {field(426,scope,short(18))}
 {field(829,"DATE / UTC",date,"#c3d1e0")}
</g>
<g class="small">
 <path d="M300 20v76" stroke="#3e4853" stroke-width="2"/>
 <text x="35" y="{48 if private else 72}" fill="#9cb9ff">{public.count} PUBLIC</text>
 {private_mobile}
 <text class="label" x="346" y="46">{scope}</text>
 <text x="346" y="96">{short(17)}</text>
 <text x="1046" y="96" fill="#c3d1e0" text-anchor="end">{date}</text>
</g>
</svg>
"""


def main():
    public = summarize(repositories())
    if not public.count:
        raise SystemExit("Empty public response. Keeping the last successful snapshot.")
    private = None
    if os.getenv("PROFILE_READ_TOKEN"):
        try:
            private = summarize(repositories(private=True), private=True)
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            print("::warning::Private metadata unavailable. Using public data only.")
    OUTPUT.write_text(render(public, private), encoding="utf-8")


if __name__ == "__main__":
    main()
