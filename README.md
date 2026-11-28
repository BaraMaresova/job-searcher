# Job Searcher

Ranní přehled pracovních nabídek z [Cocumy](https://www.cocuma.cz/jobs/), [jobs.cz](https://www.jobs.cz/), [prace.cz](https://www.prace.cz/), [StartupJobs](https://www.startupjobs.cz/) a [LinkedInu](https://www.linkedin.com/jobs/), seřazený podle shody se skills a požadavky uživatele. Inzeráty se třídí na **Pryč / Možná / Beru** a žádosti se sledují v záložce „Moje žádosti“.

Běží zdarma: inzeráty stahuje GitHub Actions každé ráno, stránku hostuje GitHub Pages. Profil, třídění a žádosti jsou uložené jen v prohlížeči uživatele (se zálohou do souboru).

Návrh: [docs/superpowers/specs/2026-11-25-job-searcher-design.md](docs/superpowers/specs/2026-11-25-job-searcher-design.md)

## Jak to funguje

```
GitHub Actions (denně 3:30 UTC) → scraper/ → data/jobs.json, data/status.json → GitHub Pages (web/)
```

- `scraper/sources/cocuma.py`: HTML seznam + detail (popis, web firmy).
- `scraper/sources/startupjobs.py`: jejich veřejné JSON API (vyhledávání, detail, profil firmy).
- `scraper/sources/jobscz.py`: přes Playwright (headless Chromium), protože plný web je za AWS WAF. Popis se doplňuje z detailu u nových inzerátů (max. 120 za běh).
- `scraper/sources/pracecz.py`: HTML seznam + JSON-LD z detailu (popis, benefity, plat).
- `scraper/sources/linkedin.py`: veřejné rozhraní pro nepřihlášené (jobs-guest). LinkedIn rychle omezuje počet požadavků, proto se stahuje pomalu a při odmítnutí přestane.
- Indeed není: cz.indeed.com vrací robotům bezpečnostní kontrolu (Cloudflare) a tu aplikace neobchází.
- `scraper/run.py`: sloučí stejný inzerát z více webů (stejný název a firma) do jednoho, ostatní označí `dup_of`.
- `web/matching.js`: kdy se inzerát zobrazí a skóre shody (čisté funkce, testované). Zobrazí se, když sedí název pozice nebo obsahuje aspoň dva klíčové skills (váha 3). Požadavky (zmínka v textu, plat, lokalita) nic nevyřazují, jen zvyšují shodu.
- `web/storage.js`: localStorage, export a import zálohy.
- `web/tips.json`: obecné tipy na pohovor.

## Hledané pozice

Které pozice se stahují z jobs.cz, prace.cz, StartupJobs a LinkedInu, určuje `config/searches.json`. Cocuma se stahuje celá. Hledané pozice v profilu uživatele pak vybírají mezi staženými inzeráty. Pro novou oblast hledání je potřeba ji přidat do configu.

## Lokální vývoj

```bash
python3.12 -m venv .venv
```

```bash
.venv/bin/pip install -r requirements.txt && .venv/bin/python -m playwright install chromium
```

Stažení dat (jen některé zdroje: `--only cocuma,startupjobs`):

```bash
.venv/bin/python -m scraper.run
```

Testy:

```bash
.venv/bin/python -m pytest -q && node --test tests/
```

Náhled: `python3 -m http.server 8090` v kořeni repozitáře a otevřít <http://localhost:8090/web/>.

## Nasazení na GitHub

1. Vytvořit **veřejný** repozitář `job-searcher` na GitHubu (GitHub Pages zdarma vyžaduje veřejný repozitář) a pushnout.
2. V nastavení repozitáře: **Settings → Pages → Source: GitHub Actions**.
3. **Actions → Stažení inzerátů a nasazení → Run workflow** spustí první stažení. Dál běží samo každé ráno.
4. Adresa stránky bude `https://<uživatel>.github.io/job-searcher/`.

Když některý web změní strukturu, workflow pořád nasadí stránku se staršími daty daného zdroje a v aplikaci se ukáže upozornění, že stažení selhalo. Opravit pak stačí parser v `scraper/sources/` a uložit novou ukázku do `tests/fixtures/`.
