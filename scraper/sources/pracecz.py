"""prace.cz: server vrací HTML. Vyhledávání přes /hledat/?keywords[]=…, 40 inzerátů na stránku.

Detail inzerátu obsahuje JSON-LD JobPosting s celým popisem a seznam benefitů.
Detail se stahuje jen u inzerátů, které ještě neznáme.
"""
from __future__ import annotations

import json
import re
from urllib.parse import quote, urljoin

from bs4 import BeautifulSoup

from scraper.models import Company, Job, clean_text, guess_remote, normalize_employment, parse_salary

BASE = "https://www.prace.cz"
PAGES_PER_SEARCH = 3
MAX_DETAILS = 150  # strop nově stahovaných detailů za jeden běh


def search_url(query: str, page: int) -> str:
    url = f"{BASE}/hledat/?keywords%5B%5D={quote(query)}"
    return url if page == 1 else f"{url}&page={page}"


def parse_list(html: str) -> list:
    soup = BeautifulSoup(html, "lxml")
    jobs = []
    for card in soup.select('article[id^="advert-"]'):
        link = card.select_one('a[data-testid="advert-link"]')
        if not link:
            continue
        uid = card["id"].removeprefix("advert-")
        fields = {}
        for label in card.select("span.accessibility-hidden"):
            key = clean_text(label.get_text()).rstrip(" :")
            value = clean_text(label.parent.get_text(" ")).split(":", 1)[-1].strip()
            fields[key] = value
        lo, hi = parse_salary(fields.get("Plat", ""))
        employment = normalize_employment(
            "plny" if "Plný" in e else "castecny" if "Zkrácený" in e else e
            for e in fields.get("Typ úvazku", "").split(","))
        title = clean_text(link.get_text())
        jobs.append(Job(
            id=f"pracecz:{uid}",
            source="pracecz",
            url=urljoin(BASE, link["href"].split("?")[0]),
            title=title,
            company=Company(name=fields.get("Název firmy", "")),
            location=fields.get("Lokalita"),
            remote=guess_remote(title),
            employment=employment,
            salary_min=lo,
            salary_max=hi,
            description=title,
        ))
    return jobs


def has_next_page(html: str, page: int) -> bool:
    return re.search(rf"keywords[^\"']*?[?&;]page={page + 1}\b", html) is not None


def parse_detail(html: str) -> dict:
    """Vrátí {description, benefits, employment, salary_min, salary_max} z JSON-LD a benefitů."""
    soup = BeautifulSoup(html, "lxml")
    posting = {}
    for script in soup.select('script[type="application/ld+json"]'):
        try:
            data = json.loads(script.string or "")
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and data.get("@type") == "JobPosting":
            posting = data
            break
    description = clean_text(BeautifulSoup(posting.get("description") or "", "lxml").get_text(" "))
    benefits = [clean_text(b.get_text(" ")) for b in soup.select('[data-testid^="benefit-item"]')]
    value = ((posting.get("baseSalary") or {}).get("value") or {})
    monthly = value.get("unitText") == "MONTH"
    return {
        "description": description,
        "benefits": [b for b in benefits if b],
        "employment": normalize_employment(posting.get("employmentType") or []),
        "salary_min": value.get("minValue") if monthly else None,
        "salary_max": value.get("maxValue") if monthly else None,
    }


def apply_detail(job: Job, detail: dict) -> Job:
    if detail["description"]:
        job.description = f"{job.title}. {detail['description']}"
    job.tags = detail["benefits"]
    job.remote = guess_remote(" ".join([job.description, *job.tags])) or job.remote
    job.employment = job.employment or detail["employment"]
    if job.salary_min is None and detail["salary_min"]:
        job.salary_min = int(detail["salary_min"])
        job.salary_max = int(detail["salary_max"] or detail["salary_min"])
    return job


def fetch(client, searches: list, known: dict) -> list:
    found = {}
    for query in searches:
        for page in range(1, PAGES_PER_SEARCH + 1):
            html = client.get(search_url(query, page)).text
            for job in parse_list(html):
                found.setdefault(job.id, job)
            if not has_next_page(html, page):
                break

    details = 0
    jobs = []
    for job in found.values():
        prev = known.get(job.id)
        if prev and prev.get("description") != prev.get("title"):
            job.description = prev.get("description") or job.description
            job.tags = prev.get("tags") or []
            job.remote = prev.get("remote") or job.remote
        elif details < MAX_DETAILS:
            details += 1
            try:
                apply_detail(job, parse_detail(client.get(job.url).text))
            except Exception:
                pass  # inzerát zůstane jen s údaji z karty
        jobs.append(job)
    return jobs
