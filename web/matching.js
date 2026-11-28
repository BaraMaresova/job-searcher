// Vyhodnocení inzerátu proti profilu. Čisté funkce bez DOM, testované v tests/matching.test.js.
//
// Inzerát se zobrazí, když sedí název pozice NEBO obsahuje aspoň KEY_SKILLS_NEEDED klíčových
// skills (váha KEY_LEVEL). Obecné skills (angličtina…) samy inzerát nezobrazí, jen zvedají shodu.
// Požadavky nic nevyřazují, jen zvyšují procento shody. Vyřazují jen „zakázaná slova“.

export const REQ_KINDS = ["text", "salary", "location"];
export const KEY_LEVEL = 3;
export const KEY_SKILLS_NEEDED = 2;

/** Malá písmena, bez diakritiky, bez pomlček („E-shop“ → „eshop“). */
export function fold(text) {
  return String(text || "")
    .toLowerCase()
    .normalize("NFKD")
    .replace(/[̀-ͯ]/g, "")
    .replace(/-/g, "");
}

/** Text připravený na hledání celých slov: „ google ads ga4 “. */
function words(text) {
  return " " + fold(text).replace(/[^a-z0-9+#.]+/g, " ").replace(/\.(\s|$)/g, " ").trim() + " ";
}

function escapeRe(s) {
  return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

/** Celé slovo; u slov od 4 znaků toleruje české koncovky („pohovor“ najde i „pohovorů“). */
function containsWord(haystackWords, needle) {
  const n = words(needle).trim();
  if (!n) return false;
  const last = n.split(" ").pop();
  const suffix = last.length >= 4 ? "[a-z]{0,4}" : "";
  return new RegExp(" " + escapeRe(n) + suffix + " ").test(haystackWords);
}

function matchesAny(w, names) {
  return names.filter(Boolean).some((n) => containsWord(w, n));
}

// Režim práce zjištěný scraperem se počítá jako text inzerátu (pro požadavek „home office“).
const MODE_WORDS = { remote: "remote home office", hybrid: "hybrid home office", onsite: "" };

export function jobText(job) {
  return [job.title, job.description, (job.tags || []).join(" ")].join(" ");
}

function requirementWords(job) {
  return words([jobText(job), job.location || "", MODE_WORDS[job.remote] || ""].join(" "));
}

/** Splňuje inzerát požadavek? true / false / null (nejde posoudit, např. plat není uvedený). */
export function checkRequirement(job, req, w = requirementWords(job)) {
  if (req.kind === "salary") {
    const min = Number(req.min) || 0;
    const top = job.salary_max ?? job.salary_min;
    const emp = job.employment || [];
    if (!min || top == null) return null;
    if (emp.length && !emp.includes("plny")) return null; // plat za zkrácený úvazek nesrovnáváme
    return top >= min;
  }
  if (req.kind === "location") {
    const remote = job.remote === "remote" || matchesAny(w, ["full remote", "plne remote", "100% remote"]);
    if (req.remoteOk && remote) return true;
    const places = (req.places || []).filter(Boolean);
    if (!places.length || !job.location) return null;
    const loc = fold(job.location);
    return places.some((p) => loc.includes(fold(p).trim()));
  }
  return matchesAny(w, [req.name, ...(req.aliases || [])]);
}

export function skillScore(text, skills) {
  const w = words(text);
  let total = 0;
  let got = 0;
  let key = 0;
  const matched = [];
  const missing = [];
  for (const s of skills) {
    if (!s || !s.name) continue;
    const weight = Number(s.level) || 2;
    total += weight;
    if (matchesAny(w, [s.name, ...(s.aliases || [])])) {
      got += weight;
      if (weight >= KEY_LEVEL) key += 1;
      matched.push(s.name);
    } else {
      missing.push(s.name);
    }
  }
  return { score: total ? Math.round((got / total) * 100) : 0, matched, missing, got, total, key };
}

/**
 * Vrátí {
 *   pass: inzerát se zobrazí (sedí pozice nebo klíčové skills a nemá zakázané slovo),
 *   positionMatch, skillPercent, banned,
 *   score: celková shoda 0–100 ze skills i požadavků podle vah,
 *   matched / missing: skills, reqMet / reqMissed: požadavky (neposouditelné nejsou v žádném),
 *   reasons: proč se inzerát nezobrazuje (pro přepínač „i ostatní“),
 * }
 */
export function evaluate(job, profile) {
  const text = jobText(job);
  const title = fold(job.title);

  const positions = (profile.positions || []).filter(Boolean);
  const positionMatch = positions.some((p) => title.includes(fold(p).trim()));
  const banned = (profile.banned || []).filter(Boolean).some((b) => fold(text).includes(fold(b).trim()));
  const skills = skillScore(text, profile.skills || []);

  let total = skills.total;
  let got = skills.got;
  const reqMet = [];
  const reqMissed = [];
  const w = requirementWords(job);
  for (const r of profile.requirements || []) {
    if (!r || !r.name) continue;
    const ok = checkRequirement(job, r, w);
    if (ok === null) continue;
    const weight = Number(r.level) || 2;
    total += weight;
    if (ok) {
      got += weight;
      reqMet.push(r.name);
    } else {
      reqMissed.push(r.name);
    }
  }

  const relevant = positionMatch || skills.key >= KEY_SKILLS_NEEDED;
  const reasons = [];
  if (!relevant) reasons.push("jiná pozice");
  if (banned) reasons.push("zakázané slovo");
  return {
    pass: reasons.length === 0,
    reasons,
    positionMatch,
    skillPercent: skills.score,
    banned,
    score: total ? Math.round((got / total) * 100) : 0,
    matched: skills.matched,
    missing: skills.missing,
    reqMet,
    reqMissed,
  };
}

/** Pořadí: nové od minula nahoře, pak podle skóre, pak podle data. */
export function sortJobs(items) {
  return items.slice().sort((a, b) =>
    (b.isNew - a.isNew) ||
    (b.result.score - a.result.score) ||
    String(b.job.first_seen).localeCompare(String(a.job.first_seen)));
}

/** Je inzerát nový od poslední návštěvy? prevDay = den předchozí návštěvy (YYYY-MM-DD) nebo null. */
export function isNewSince(job, prevDay) {
  if (!prevDay) return true;
  return String(job.first_seen) > prevDay;
}

export function profilesEqual(a, b) {
  return JSON.stringify(a) === JSON.stringify(b);
}
