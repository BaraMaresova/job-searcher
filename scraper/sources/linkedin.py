"""LinkedIn: veřejné rozhraní pro nepřihlášené návštěvníky (jobs-guest), bez účtu a bez API klíče.

LinkedIn rychle omezuje počet požadavků (HTTP 429), proto se stahuje pomalu, s pauzami
a jen pár stránek. Detail (popis) se stahuje jen u nových inzerátů a s horním stropem.
Když LinkedIn požadavky odmítne, inzeráty zůstanou bez popisu, ostatní zdroje to neovlivní.
"""
from __future__ import annotations

import time
from urllib.parse import quote

import httpx
from bs4 import BeautifulSoup

from scraper.models import Company, Job, clean_text, guess_remote, normalize_employment

API = "https://www.linkedin.com/jobs-guest/jobs/api"
LOCATION = "Czechia"
PAGES_PER_SEARCH = 2  # 10 inzerátů na stránku
MAX_DETAILS = 40
PAUSE = 5.0
RETRY_PAUSES = (15, 45)


def search_url(query: str, start: int) -> str:
    # f_TPR=r2592000: inzeráty z posledních 30 dní
    return (f"{API}/seeMoreJobPostings/search?keywords={quote(query)}"
            f"&location={LOCATION}&f_TPR=r2592000&start={start}")


def parse_list(html: str) -> list:
    soup = BeautifulSoup(html, "lxml")
    jobs = []
    for card in soup.select("div.base-search-card[data-entity-urn]"):
        jid = card["data-entity-urn"].rsplit(":", 1)[-1]

        def text(sel):
            el = card.select_one(sel)
            return clean_text(el.get_text(" ")) if el else None

        title = text("h3.base-search-card__title") or ""
        company_link = card.select_one("h4.base-search-card__subtitle a")
        location = text(".job-search-card__location")
        jobs.append(Job(
            id=f"linkedin:{jid}",
            source="linkedin",
            url=f"https://www.linkedin.com/jobs/view/{jid}/",
            title=title,
            company=Company(
                name=text("h4.base-search-card__subtitle") or "",
                profile_url=company_link["href"].split("?")[0] if company_link else None,
            ),
            location=location,
            remote=guess_remote(" ".join([title, location or ""])),
            description=title,
        ))
    return jobs


_EMPLOYMENT_CS = {"plný úvazek": "plny", "full-time": "plny", "částečný úvazek": "castecny",
                  "part-time": "castecny", "smlouva": "kontrakt", "contract": "kontrakt"}


def parse_detail(html: str) -> dict:
    soup = BeautifulSoup(html, "lxml")
    body = soup.select_one(".show-more-less-html__markup")
    criteria = {}
    for li in soup.select("li.description__job-criteria-item"):
        head = li.select_one("h3")
        val = li.select_one("span")
        if head and val:
            criteria[clean_text(head.get_text())] = clean_text(val.get_text())
    employment = []
    for key, value in criteria.items():
        if key in ("Druh zaměstnání", "Employment type"):
            employment = normalize_employment([_EMPLOYMENT_CS.get(value.lower(), value)])
    return {
        "description": clean_text(body.get_text(" ")) if body else "",
        "employment": employment,
    }


def _get(client, url: str):
    """GET s pauzou a opakováním při 429. Vrátí text nebo None."""
    for wait in (0, *RETRY_PAUSES):
        if wait:
            time.sleep(wait)
        time.sleep(PAUSE)
        try:
            return client.get(url).text
        except httpx.HTTPStatusError as e:
            if e.response.status_code != 429:
                raise
    return None


def fetch(client, searches: list, known: dict) -> list:
    found = {}
    blocked = False  # LinkedIn odmítá i po opakování: zbytek přeskočit
    for query in searches:
        for page in range(PAGES_PER_SEARCH):
            html = None if blocked else _get(client, search_url(query, page * 10))
            if html is None:
                blocked = True
                break
            batch = parse_list(html)
            for job in batch:
                found.setdefault(job.id, job)
            if len(batch) < 10:
                break

    details = 0
    jobs = []
    for job in found.values():
        prev = known.get(job.id)
        if prev and prev.get("description") != prev.get("title"):
            job.description = prev["description"]
            job.employment = prev.get("employment") or []
            job.remote = prev.get("remote") or job.remote
        elif details < MAX_DETAILS and not blocked:
            details += 1
            try:
                html = _get(client, f"{API}/jobPosting/{job.id.split(':')[1]}")
            except Exception:
                html = ""
            blocked = html is None
            if html:
                d = parse_detail(html)
                if d["description"]:
                    job.description = f"{job.title}. {d['description']}"
                    job.remote = guess_remote(job.description) or job.remote
                job.employment = d["employment"]
        jobs.append(job)
    return jobs
