// Uložení dat v prohlížeči (localStorage) a záloha do souboru.

const PREFIX = "jobsearcher:v1:";
// Profil v2 (skills + požadavky jako samostatné seznamy). Starý profil v1 se ignoruje.
const KEYS = ["profileDefault2", "profileWorking2", "triage", "applications", "lastDay", "prevDay"];

export const DEFAULT_PROFILE = {
  positions: ["recruit", "talent acquisition", "talent specialist", "talent partner", "talent sourc", "sourcer", "nábor", "headhunt"],
  skills: [
    { name: "LinkedIn search", aliases: ["LinkedIn Recruiter", "LinkedIn sourcing", "vyhledávání na LinkedInu", "LinkedIn Talent"], level: 3 },
    { name: "Boolean search", aliases: ["boolean", "booleovské vyhledávání", "x-ray"], level: 3 },
    { name: "Prescreening", aliases: ["pre-screening", "screening", "předvýběr", "telefonický pohovor"], level: 2 },
    { name: "Vedení pohovorů", aliases: ["pohovor", "pohovory", "vedení pohovorů", "interviewing", "conducting interviews", "behaviorální"], level: 3 },
    { name: "Angličtina", aliases: ["English", "AJ", "anglický jazyk", "anglicky"], level: 2 },
    { name: "Sourcing", aliases: ["active sourcing", "headhunting", "přímé oslovování", "direct search"], level: 2 },
    { name: "ATS", aliases: ["Teamio", "Greenhouse", "Workable", "Recruitee", "Lever", "SmartRecruiters"], level: 1 },
  ],
  requirements: [
    { name: "Home office", kind: "text", aliases: ["home office", "homeoffice", "práce z domova", "z domova", "remote", "hybrid", "hybridní", "work from home"], level: 3 },
    { name: "Employer branding", kind: "text", aliases: ["employer brand", "EVP", "značka zaměstnavatele"], level: 1 },
    { name: "HR marketing", kind: "text", aliases: ["recruitment marketing", "náborový marketing", "náborové kampaně"], level: 1 },
    { name: "Plat od 40 000 Kč", kind: "salary", min: 40000, level: 2 },
    { name: "Praha nebo remote", kind: "location", places: ["Praha", "Prague"], remoteOk: true, level: 3 },
  ],
  banned: [],
};

function read(key, fallback) {
  try {
    const raw = localStorage.getItem(PREFIX + key);
    return raw == null ? fallback : JSON.parse(raw);
  } catch {
    return fallback;
  }
}

function write(key, value) {
  localStorage.setItem(PREFIX + key, JSON.stringify(value));
}

const clone = (x) => JSON.parse(JSON.stringify(x));

export const store = {
  defaultProfile: () => read("profileDefault2", clone(DEFAULT_PROFILE)),
  workingProfile() {
    return read("profileWorking2", null) || this.defaultProfile();
  },
  setWorking: (p) => write("profileWorking2", p),
  saveAsDefault(p) {
    write("profileDefault2", p);
    write("profileWorking2", p);
  },
  resetToDefault() {
    const d = this.defaultProfile();
    write("profileWorking2", d);
    return clone(d);
  },

  triage: () => read("triage", {}),
  setTriage(id, state) {
    const t = this.triage();
    if (state) t[id] = { state, at: new Date().toISOString() };
    else delete t[id];
    write("triage", t);
  },

  applications: () => read("applications", {}),
  saveApplication(id, app) {
    const a = this.applications();
    a[id] = app;
    write("applications", a);
  },
  removeApplication(id) {
    const a = this.applications();
    delete a[id];
    write("applications", a);
  },

  /** Zaznamená dnešní návštěvu. Vrátí den předchozí návštěvy (pro „nové od minula“). */
  registerVisit(today) {
    const last = read("lastDay", null);
    if (last !== today) {
      write("prevDay", last);
      write("lastDay", today);
    }
    return read("prevDay", null);
  },

  exportAll() {
    const out = { app: "job-searcher", version: 2, exported_at: new Date().toISOString() };
    for (const k of KEYS) out[k] = read(k, null);
    return out;
  },
  importAll(data) {
    if (!data || data.app !== "job-searcher") throw new Error("Tohle není záloha z Job Searcheru.");
    for (const k of KEYS) {
      if (data[k] === null || data[k] === undefined) localStorage.removeItem(PREFIX + k);
      else write(k, data[k]);
    }
  },
};
