import test from "node:test";
import assert from "node:assert/strict";
import { evaluate, fold, skillScore, checkRequirement, isNewSince, sortJobs } from "../web/matching.js";
import { DEFAULT_PROFILE } from "../web/storage.js";

const profile = {
  positions: ["recruit", "talent acquisition"],
  banned: ["call centrum"],
  skills: [
    { name: "Boolean search", aliases: ["boolean", "x-ray"], level: 3 },
    { name: "Vedení pohovorů", aliases: ["pohovor", "interview"], level: 3 },
    { name: "SQL", aliases: [], level: 1 },
  ],
  requirements: [
    { name: "Home office", kind: "text", aliases: ["home office", "práce z domova"], level: 2 },
    { name: "Plat od 40 000 Kč", kind: "salary", min: 40000, level: 2 },
    { name: "Praha nebo remote", kind: "location", places: ["Praha"], remoteOk: true, level: 2 },
  ],
};

const base = {
  title: "Recruiter (m/ž)",
  description: "Hledání kandidátů přes Boolean search a vedení pohovorů.",
  location: "Praha 5",
  remote: null,
  employment: ["plny"],
  salary_min: 45000,
  salary_max: 55000,
  tags: [],
};

test("fold odstraní diakritiku a pomlčky", () => {
  assert.equal(fold("Pre-screening Náborář"), "prescreening naborar");
});

test("sedící pozice se zobrazí", () => {
  const r = evaluate(base, profile);
  assert.equal(r.pass, true);
  assert.equal(r.positionMatch, true);
});

test("jiný název a jen jeden klíčový skill: skryje se", () => {
  const r = evaluate({ ...base, title: "Office manager", description: "Vedení pohovorů s uchazeči." }, profile);
  assert.deepEqual(r.reasons, ["jiná pozice"]);
});

test("jiný název, ale dva klíčové skills: zobrazí se taky", () => {
  const r = evaluate({ ...base, title: "HR Business Partner" }, profile);
  assert.equal(r.positionMatch, false);
  assert.equal(r.pass, true);
});

test("jiný název a žádné skills: skryje se", () => {
  const r = evaluate({ ...base, title: "Účetní", description: "Fakturace a účetnictví." }, profile);
  assert.deepEqual(r.reasons, ["jiná pozice"]);
});

test("požadavky nevyřazují, jen snižují shodu", () => {
  const ok = evaluate(base, profile);
  const worse = evaluate({ ...base, location: "Brno", salary_min: 30000, salary_max: 35000 }, profile);
  assert.equal(worse.pass, true);
  assert.ok(worse.score < ok.score);
  assert.deepEqual(worse.reqMissed, ["Home office", "Plat od 40 000 Kč", "Praha nebo remote"]);
});

test("plat: neuvedený ani zkrácený úvazek se nepočítá", () => {
  const req = profile.requirements[1];
  assert.equal(checkRequirement({ ...base, salary_min: null, salary_max: null }, req), null);
  assert.equal(checkRequirement({ ...base, employment: ["castecny"], salary_max: 20000 }, req), null);
  assert.equal(checkRequirement({ ...base, salary_max: 39000 }, req), false);
  assert.equal(checkRequirement(base, req), true);
});

test("lokalita: Praha i remote splní, Brno ne, neznámá se nepočítá", () => {
  const req = profile.requirements[2];
  assert.equal(checkRequirement(base, req), true);
  assert.equal(checkRequirement({ ...base, location: "Brno" }, req), false);
  assert.equal(checkRequirement({ ...base, location: "Brno", remote: "remote" }, req), true);
  assert.equal(checkRequirement({ ...base, location: null }, req), null);
});

test("home office se pozná z textu i z režimu práce", () => {
  const req = profile.requirements[0];
  assert.equal(checkRequirement({ ...base, description: "Možnost práce z domova 2 dny." }, req), true);
  assert.equal(checkRequirement({ ...base, remote: "hybrid" }, req), true);
  assert.equal(checkRequirement(base, req), false);
});

test("zakázané slovo inzerát skryje", () => {
  const r = evaluate({ ...base, description: "Práce v call centru… call centrum" }, profile);
  assert.deepEqual(r.reasons, ["zakázané slovo"]);
});

test("skóre skills počítá váhy, synonyma a české koncovky", () => {
  const r = skillScore("Používáme x-ray a vedeme pohovory", profile.skills);
  assert.deepEqual(r.matched, ["Boolean search", "Vedení pohovorů"]);
  assert.deepEqual(r.missing, ["SQL"]);
  assert.equal(r.score, 86);
  assert.equal(r.key, 2);
});

test("krátké skills se hledají jako celá slova", () => {
  assert.deepEqual(skillScore("Používáme MySQL", profile.skills).matched, []);
  assert.deepEqual(skillScore("Znalost SQL výhodou", profile.skills).matched, ["SQL"]);
});

test("výchozí profil: recruiterský inzerát z praxe", () => {
  const job = {
    title: "Senior Talent Acquisition Sourcer",
    description: "Aktivní sourcing přes LinkedIn Recruiter, boolean vyhledávání, pre-screening kandidátů. Angličtina. Home office 2 dny v týdnu.",
    location: "Hlavní město Praha", remote: "hybrid", employment: ["plny"], salary_min: null, salary_max: null, tags: [],
  };
  const r = evaluate(job, DEFAULT_PROFILE);
  assert.equal(r.pass, true);
  for (const s of ["LinkedIn search", "Boolean search", "Prescreening", "Angličtina", "Sourcing"]) assert.ok(r.matched.includes(s), s);
  assert.ok(r.reqMet.includes("Home office") && r.reqMet.includes("Praha nebo remote"));
});

test("nové od minula a řazení", () => {
  assert.equal(isNewSince({ first_seen: "2026-11-25" }, "2026-11-24"), true);
  assert.equal(isNewSince({ first_seen: "2026-11-24" }, "2026-11-24"), false);
  const a = { isNew: false, result: { score: 90 }, job: { first_seen: "1" } };
  const b = { isNew: true, result: { score: 10 }, job: { first_seen: "1" } };
  assert.deepEqual(sortJobs([a, b]), [b, a]);
});
