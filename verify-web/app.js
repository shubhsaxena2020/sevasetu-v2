import { verifyText, textFromFragment } from "./verify.js";

const out = document.getElementById("result");
const paste = document.getElementById("paste");

const TITLES = {
  verified: "Verified",
  tampered: "Not verified: altered or invalid",
  unknown_issuer: "Unknown issuer",
  invalid: "Not a certificate",
};

const KINDS = { government: "Government body", ngo: "NGO", institution: "Institution", company: "Company", individual: "Individual" };

function el(tag, text, cls) {
  const e = document.createElement(tag);
  if (text !== undefined) e.textContent = text;
  if (cls) e.className = cls;
  return e;
}

function row(dl, label, value) {
  if (value === undefined || value === null || value === "") return;
  dl.append(el("dt", label));
  const dd = el("dd");
  if (value instanceof Node) dd.append(value); else dd.textContent = String(value);
  dl.append(dd);
}

function fmtDate(s) {
  const d = new Date(s);
  return Number.isNaN(d.getTime()) ? String(s) : d.toLocaleDateString(undefined, { year: "numeric", month: "long", day: "numeric", timeZone: "UTC" }) + " (UTC)";
}

function render(r) {
  out.replaceChildren();
  out.className = `result ${r.status}`;
  out.append(el("p", TITLES[r.status], "verdict"));
  if (r.status === "verified") {
    out.append(el("p", "The issuer's signature is valid and the details below are exactly what was issued.", "reason"));
  } else {
    out.append(el("p", r.reason, "reason"));
  }
  if (r.status === "verified" && r.keyKind === "test") out.append(el("p", "This certificate was signed with a published test key, so it is a sample, not a real certificate.", "note"));
  if (r.status === "verified" && r.keyKind === "development") out.append(el("p", "Signed with the development issuer key. Fine for a demo; a live service would use its own production key.", "note"));
  if (r.status !== "verified" && r.details) out.append(el("p", "The details below are shown for reference only and cannot be trusted.", "note"));

  const d = r.details;
  if (d) {
    const dl = el("dl");
    const c = d.claims || {};
    row(dl, "Achievement", c.achievement);
    row(dl, "Hours", c.hours);
    if (c.teamRole) row(dl, "Team role", c.teamRole);
    if (c.confirmedBy) row(dl, "Confirmed by", `${KINDS[c.confirmedBy.kind] || c.confirmedBy.kind || "a poster"} (${c.confirmedBy.verified ? "verified" : "not verified"})`);
    if (Array.isArray(c.skills) && c.skills.length) {
      const ul = el("ul", undefined, "skills");
      for (const s of c.skills) ul.append(el("li", String(s)));
      row(dl, "Skills", ul);
    }
    row(dl, "Issuer", d.issuer);
    row(dl, "Issued", d.issuedAt && fmtDate(d.issuedAt));
    row(dl, "Certificate ID", d.id);
    if (dl.childElementCount) out.append(dl);
  }
  out.append(el("p", "Checked in your browser. Nothing was sent anywhere.", "small"));
  out.hidden = false;
}

async function run(text) {
  render(await verifyText(text));
}

document.getElementById("check").addEventListener("click", () => {
  if (!paste.value.trim()) return;
  run(paste.value);
  out.scrollIntoView({ block: "start" });
});

async function fromFragment() {
  if (!location.hash) return;
  let text;
  try { text = textFromFragment(location.hash); } catch { text = undefined; }
  if (text === null) return;
  if (text === undefined) return render({ status: "invalid", reason: "The link is damaged: its certificate data could not be read." });
  await run(text);
}

addEventListener("hashchange", fromFragment);
fromFragment();
