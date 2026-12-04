"""Build dated issues and check the deployed bytes against the build manifest."""
import argparse
from datetime import date
from hashlib import sha256
from html import escape
import json
from pathlib import Path
from string import Template
from time import sleep
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
LEGACY = "2026-11-27"
DAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
MONTHS = "January February March April May June July August September October November December".split()


def iso(value):
    if not isinstance(value, str) or date.fromisoformat(value).isoformat() != value:
        raise ValueError("Expected a YYYY-MM-DD date")
    return value


def label(value):
    day = date.fromisoformat(value)
    return f"{DAYS[day.weekday()]}, {MONTHS[day.month - 1]} {day.day}, {day.year}"


def problems(value, shape, path, issue_date):
    if isinstance(shape, dict):
        if not isinstance(value, dict):
            yield f"{path}: expected an object"
            return
        for key in sorted(set(shape) - set(value)):
            yield f"{path}.{key}: missing required field"
        for key in sorted(set(value) - set(shape)):
            yield f"{path}.{key}: unexpected field"
        for key, rule in shape.items():
            if key in value:
                yield from problems(value[key], rule, f"{path}.{key}", issue_date)
    elif isinstance(shape, list):
        if not isinstance(value, list) or not value:
            yield f"{path}: expected a nonempty list"
            return
        for index, item in enumerate(value, start=1):
            yield from problems(item, shape[0], f"{path}[{index}]", issue_date)
    elif not isinstance(value, str) or not value.strip():
        yield f"{path}: expected nonempty text"
    elif shape == "date":
        if not valid_date(value):
            yield f"{path}: expected a valid YYYY-MM-DD date"
        elif path != "edition.date" and issue_date and value > issue_date:
            yield f"{path}: source date is after the edition date"
    elif shape == "url":
        try:
            url = urlsplit(value)
            valid = url.scheme == "https" and url.hostname and not (url.username or url.password)
        except ValueError:
            valid = False
        if not valid:
            yield f"{path}: expected an HTTPS source URL"


def valid_date(value):
    try:
        return iso(value)
    except ValueError:
        return None


SOURCE = {"title": str, "url": "url", "date": "date"}
SECTION = {
    "category": str, "title": str, "what": str, "why": str,
    "action": str, "visual": [str], "sources": [SOURCE],
}
SCHEMA = {
    "date": "date", "label": str, "joke": str,
    "brief": [{"title": str, "summary": str}],
    "sections": [SECTION], "research": str,
}


def load(file):
    issue = json.loads(file.read_text(encoding="utf-8"))
    day = valid_date(issue.get("date")) if isinstance(issue, dict) else None
    errors = list(problems(issue, SCHEMA, "edition", day))
    if day and (day != file.stem or day <= LEGACY):
        errors.append(f"edition.date: must match the filename and be later than {LEGACY}")
    if errors:
        raise ValueError("\n".join(errors))
    return issue


def load_issues():
    files = sorted((ROOT / "content").glob("*.json"), reverse=True)
    if not files:
        raise ValueError("No master content files found")
    issues = []
    errors = []
    for file in files:
        try:
            issues.append(load(file))
        except (OSError, ValueError) as error:
            errors.extend(f"{file.name}: {line}" for line in str(error).splitlines())
    if errors:
        raise ValueError("\n".join(errors))
    return issues


def render(issue, dates, homepage=False):
    cards = []
    for number, item in enumerate(issue["brief"], 1):
        cards.append(f'<div class="brief-item"><span class="brief-number">{number:02}</span>'
                     f'<div><strong>{escape(item["title"])}</strong><p>{escape(item["summary"])}</p></div></div>')
    sections = []
    for section in issue["sections"]:
        sources = " · ".join(
            f'<a href="{escape(s["url"])}">{escape(s["title"])}</a> ({s["date"]})'
            for s in section["sources"]
        )
        visual = "".join(f"<li>{escape(item)}</li>" for item in section["visual"])
        sections.append(f'<section class="issue-section"><p class="section-kicker">{escape(section["category"])}</p>'
                        f'<h2>{escape(section["title"])}</h2><p><strong>What happened.</strong> {escape(section["what"])}</p>'
                        f'<p><strong>Why it matters.</strong> {escape(section["why"])}</p>'
                        f'<div class="visual-card"><ul>{visual}</ul></div>'
                        f'<p><strong>Try this.</strong> {escape(section["action"])}</p><p>{sources}</p></section>')
    archive = "".join(
        f'<li><a href="{"editions/" if homepage else ""}{day}.html">{label(day)}</a></li>' for day in dates
    )
    return Template((ROOT / "templates/edition.html").read_text(encoding="utf-8")).substitute(
        date=issue["date"], display_date=label(issue["date"]), label=escape(issue["label"]),
        joke=escape(issue["joke"]), brief="\n".join(cards), sections="\n".join(sections),
        research=escape(issue["research"]), archive=archive, home="index.html" if homepage else "../index.html",
    )


def build(output):
    issues = load_issues()
    dates = [issue["date"] for issue in issues] + [LEGACY]
    pages = {"index.html": render(issues[0], dates, True).encode()}
    for issue in issues:
        # Older dated HTML stays byte-stable as future editions are added.
        pages[f'editions/{issue["date"]}.html'] = render(
            issue, [day for day in dates if day <= issue["date"]]
        ).encode()
    pages[f"editions/{LEGACY}.html"] = (ROOT / "editions" / f"{LEGACY}.html").read_bytes()
    for name, body in pages.items():
        path = output / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
    (output / "manifest.json").write_text(
        json.dumps({name: sha256(body).hexdigest() for name, body in pages.items()}, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def verify(base, output, attempts=8):
    manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
    for attempt in range(attempts):
        try:
            for path, expected in manifest.items():
                request = Request(f"{base.rstrip('/')}/{path}?build={expected[:16]}")
                with urlopen(request, timeout=15) as response:
                    if response.geturl().split("?")[0] != request.full_url.split("?")[0]:
                        raise ValueError(f"Unexpected redirect for {path}")
                    if response.status != 200 or sha256(response.read()).hexdigest() != expected:
                        raise ValueError(f"Unexpected content at {path}")
            return
        except (OSError, ValueError) as failure:
            if attempt + 1 == attempts:
                raise RuntimeError(f"Public edition verification failed: {failure}") from failure
            sleep(10)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path, nargs="?")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--verify")
    mode.add_argument("--check", action="store_true", help="Validate all edition masters without rendering")
    args = parser.parse_args()
    try:
        if args.check:
            print(f"Validated {len(load_issues())} edition master file(s).")
        elif args.output is None:
            parser.error("output is required unless --check is used")
        elif args.verify:
            verify(args.verify, args.output)
        else:
            build(args.output)
    except ValueError as error:
        parser.exit(1, f"{error}\n")
