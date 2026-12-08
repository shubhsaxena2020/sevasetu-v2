// Usage: node test/make-url.mjs <credential.json> [base-url]  -> prints the public verify URL
import { readFileSync } from "node:fs";
import { b64uEncodeText } from "../verify.js";

const [file, base = "https://volunteer-verify.vercel.app/"] = process.argv.slice(2);
console.log(base + "#c=" + b64uEncodeText(readFileSync(file, "utf8")));
