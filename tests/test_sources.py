import json
from pathlib import Path

from scraper.models import guess_remote, normalize_employment, parse_salary
from scraper.run import dedupe, merge
from scraper.sources import cocuma, jobscz, linkedin, pracecz, startupjobs

FIX = Path(__file__).parent / "fixtures"


def read(name):
    return (FIX / name).read_text(encoding="utf-8")


# --- Cocuma ---

def test_cocuma_list():
    cards = cocuma.parse_list(read("cocuma_list.html"))
    assert len(cards) >= 21
    first = cards[0]
    assert first["url"].startswith("https://www.cocuma.cz/")
    assert first["title"] and first["company"] and first["location"]
    assert cocuma.has_next_page(read("cocuma_list.html"), 1)


def test_cocuma_detail():
    d = cocuma.parse_detail(read("cocuma_detail.html"))
    assert "Klaviyu" in d["description"]
    assert d["website"] == "https://www.vafo.com/cs/"
    assert d["company_name"] == "VAFO"
    assert d["profile_url"].endswith("/company/vafo/")


def test_cocuma_build_job():
    card = {"url": "https://www.cocuma.cz/job/crm-automation-partner/10567/", "title": "CRM Automation Partner",
            "company": "VAFO", "location": "Chrášťany", "schedule": "Full-time"}
    job = cocuma.build_job(card, cocuma.parse_detail(read("cocuma_detail.html")))
    assert job.id == "cocuma:10567"
    assert job.employment == ["plny"]
    assert job.company.website == "https://www.vafo.com/cs/"


# --- StartupJobs ---

def test_startupjobs_build_job():
    item = startupjobs.parse_search(json.loads(read("startupjobs_search.json")))[0]
    job = startupjobs.build_job(item, json.loads(read("startupjobs_offer.json")),
                                json.loads(read("startupjobs_company.json")))
    assert job.id == "startupjobs:109215"
    assert job.url == "https://www.startupjobs.cz/nabidka/109215/product-manager-ai-first-e-commerce-marketplace"
    assert job.company.name == "Carvago s.r.o."
    assert job.company.website == "http://www.carvago.com"
    assert job.remote == "onsite"
    assert "Carvago" in job.description
    assert "<p>" not in job.description


def test_startupjobs_salary_in_hellers():
    items = startupjobs.parse_search(json.loads(read("startupjobs_search.json")))
    with_salary = [i for i in items if i.get("salary")][0]
    job = startupjobs.build_job(with_salary, None, None)
    assert job.salary_min == with_salary["salary"]["min"] // 100
    assert 10000 < job.salary_min < 1000000


# --- jobs.cz ---

def test_jobscz_list():
    jobs = jobscz.parse_list(read("jobscz_list.html"))
    assert len(jobs) == 30
    j = jobs[0]
    assert j.id.startswith("jobscz:")
    assert j.url.startswith("https://www.jobs.cz/rpd/")
    assert j.company.name and j.location
    assert any(x.salary_min for x in jobs)
    assert jobscz.has_next_page(read("jobscz_list.html"), 1)


# --- prace.cz ---

def test_pracecz_list():
    jobs = pracecz.parse_list(read("pracecz_list.html"))
    assert len(jobs) == 39
    j = next(x for x in jobs if "Talent Acquisition" in x.title)
    assert j.id == "pracecz:13acd5f2-4e0c-4519-ae56-6f4a4c21446e"
    assert j.url == "https://www.prace.cz/nabidka/13acd5f2-4e0c-4519-ae56-6f4a4c21446e/"
    assert j.company.name == "GIT Consult Czech s.r.o."
    assert j.location == "Hlavní město Praha"
    assert j.employment == ["plny"]
    first = jobs[0]
    assert (first.salary_min, first.salary_max) == (55000, 65000)
    assert not pracecz.has_next_page(read("pracecz_list.html"), 1)


def test_pracecz_detail():
    d = pracecz.parse_detail(read("pracecz_detail.html"))
    assert d["description"].startswith("Hledáš roli")
    assert "<p>" not in d["description"]
    assert "Notebook" in d["benefits"]
    assert (d["salary_min"], d["salary_max"]) == (55000, 65000)
    job = pracecz.apply_detail(pracecz.parse_list(read("pracecz_list.html"))[0], d)
    assert "Hledáš roli" in job.description and "Notebook" in job.tags


# --- LinkedIn ---

def test_linkedin_list():
    jobs = linkedin.parse_list(read("linkedin_list.html"))
    assert len(jobs) == 10
    j = jobs[0]
    assert j.id == "linkedin:4494167244"
    assert j.url == "https://www.linkedin.com/jobs/view/4494167244/"
    assert j.company.name == "Česká spořitelna"
    assert j.company.profile_url == "https://cz.linkedin.com/company/ceska-sporitelna"
    assert j.location == "Liberec"


def test_linkedin_detail():
    d = linkedin.parse_detail(read("linkedin_detail.html"))
    assert "regionální nábor" in d["description"]
    assert d["employment"] == ["plny"]


# --- pomocné funkce ---

def test_parse_salary():
    assert parse_salary("65 000 ‍–‍ 75 000 Kč") == (65000, 75000)
    assert parse_salary("od 50000 Kč") == (50000, 50000)
    assert parse_salary("bez platu") == (None, None)


def test_guess_remote_and_employment():
    assert guess_remote("Možnost občasné práce z domova") == "hybrid"
    assert guess_remote("Práce převážně z domova") == "remote"
    assert guess_remote("Kancelář v Praze") is None
    assert normalize_employment(["full-time", "contract", "Full-time"]) == ["plny", "kontrakt"]


# --- slučování ---

def _job(jid, source="cocuma", first="2026-11-01", last="2026-11-01"):
    return {"id": jid, "source": source, "first_seen": first, "last_seen": last}


def test_merge_keeps_first_seen_and_updates_last_seen():
    out = merge([_job("a")], {"cocuma": [{"id": "a", "source": "cocuma"}]}, set(), "2026-11-25")
    assert out[0]["first_seen"] == "2026-11-01" and out[0]["last_seen"] == "2026-11-25"


def test_merge_new_job_gets_today():
    out = merge([], {"cocuma": [{"id": "b", "source": "cocuma"}]}, set(), "2026-11-25")
    assert out[0]["first_seen"] == "2026-11-25"


def test_merge_expires_old_and_keeps_recent():
    existing = [_job("old", last="2026-11-01"), _job("recent", last="2026-11-20")]
    out = merge(existing, {"cocuma": [{"id": "x", "source": "cocuma"}]}, set(), "2026-11-25")
    ids = {j["id"] for j in out}
    assert "old" not in ids and "recent" in ids


def test_merge_keeps_failed_source_untouched():
    existing = [_job("j1", source="jobscz", last="2026-10-01")]
    out = merge(existing, {}, {"jobscz"}, "2026-11-25")
    assert out == existing


def _full(jid, source, title, company, first="2026-11-20", desc=""):
    return {"id": jid, "source": source, "url": f"https://{source}/{jid}", "title": title,
            "company": {"name": company}, "first_seen": first, "last_seen": first, "description": desc}


def test_dedupe_merges_same_job_from_two_sites():
    jobs = [_full("jobscz:1", "jobscz", "Recruiter (m/ž)", "Firma a.s.", "2026-11-20", "krátký"),
            _full("pracecz:x", "pracecz", "Recruiter (m/ž)", "Firma a.s.", "2026-11-25", "dlouhý popis inzerátu")]
    out = {j["id"]: j for j in dedupe(jobs)}
    assert "dup_of" not in out["jobscz:1"]
    assert out["jobscz:1"]["description"] == "dlouhý popis inzerátu"
    assert out["jobscz:1"]["also"] == [{"source": "pracecz", "url": "https://pracecz/pracecz:x"}]
    assert out["pracecz:x"]["dup_of"] == "jobscz:1"


def test_dedupe_ignores_legal_form_of_company():
    jobs = [_full("jobscz:1", "jobscz", "Recruiter", "Česká spořitelna, a.s."),
            _full("linkedin:2", "linkedin", "Recruiter", "Česká spořitelna", "2026-11-25")]
    out = {j["id"]: j for j in dedupe(jobs)}
    assert out["linkedin:2"]["dup_of"] == "jobscz:1"


def test_dedupe_keeps_same_title_on_one_site():
    jobs = [_full("pracecz:a", "pracecz", "Manažer prodejny", "Kaufland"),
            _full("pracecz:b", "pracecz", "Manažer prodejny", "Kaufland")]
    out = dedupe(jobs)
    assert all("dup_of" not in j for j in out) and len(out) == 2
