#!/usr/bin/env bash
# Tier-1 public datasets (no login). Run on the build box, not the laptop.
# Writes raw files to $DATA/raw/<name>/ and one manifest line per dataset.
# See ai-kaushal-research/sevasetu-v2/research/datasets/DATASETS.md for the ranking and licences.
set -uo pipefail
DATA="${DATA:-$HOME/sevasetu/data}"
RAW="$DATA/raw"; MAN="$DATA/manifest.jsonl"
mkdir -p "$RAW"; : > "$DATA/fetch.log"
HF=(uvx --quiet --from huggingface_hub hf download)

record() { # name source licence role
  local dir="$RAW/$1" bytes files sha
  bytes=$(du -sb "$dir" 2>/dev/null | cut -f1); files=$(find "$dir" -type f 2>/dev/null | wc -l)
  sha=$(find "$dir" -type f -not -path '*/.cache/*' -print0 2>/dev/null | sort -z | xargs -0 sha256sum 2>/dev/null | sha256sum | cut -c1-64)
  printf '{"name":"%s","source":"%s","licence":"%s","role":"%s","files":%s,"bytes":%s,"tree_sha256":"%s","retrieved_at":"%s"}\n' \
    "$1" "$2" "$3" "$4" "${files:-0}" "${bytes:-0}" "$sha" "$(date -u +%FT%TZ)" >> "$MAN"
  echo "ok   $1  files=$files bytes=$bytes" | tee -a "$DATA/fetch.log"
}
hf() { # name repo licence role [hf args...]
  local name=$1 repo=$2 lic=$3 role=$4; shift 4
  [ -n "$(ls -A "$RAW/$name" 2>/dev/null)" ] && { echo "skip $name (exists)"; return; }
  if "${HF[@]}" "$repo" --repo-type dataset --local-dir "$RAW/$name" "$@" >>"$DATA/fetch.log" 2>&1; then
    record "$name" "https://huggingface.co/datasets/$repo" "$lic" "$role"
  else echo "FAIL $name" | tee -a "$DATA/fetch.log"; fi
}
url() { # name url file licence role
  [ -s "$RAW/$1/$3" ] && { echo "skip $1 (exists)"; return; }
  mkdir -p "$RAW/$1"
  if curl -fsSL --retry 3 -o "$RAW/$1/$3" "$2"; then record "$1" "$2" "$4" "$5"
  else echo "FAIL $1" | tee -a "$DATA/fetch.log"; fi
}

kg() { # name kaggle-slug licence role [-f file]
  local name=$1 slug=$2 lic=$3 role=$4; shift 4
  [ -n "$(ls -A "$RAW/$name" 2>/dev/null)" ] && { echo "skip $name (exists)"; return; }
  mkdir -p "$RAW/$name"
  if uvx --quiet --with six kaggle datasets download -d "$slug" -p "$RAW/$name" --unzip "$@" >>"$DATA/fetch.log" 2>&1; then
    for z in "$RAW/$name"/*.zip; do [ -f "$z" ] && python3 -m zipfile -e "$z" "$RAW/$name" && rm -f "$z"; done
    record "$name" "https://www.kaggle.com/datasets/$slug" "$lic" "$role"
  else echo "FAIL $name $*" | tee -a "$DATA/fetch.log"; fi
}

[ -f "$MAN" ] || : > "$MAN"
if [ "${1:-tier1}" = "tier2" ]; then
  [ -s "$HOME/.kaggle/access_token" ] || { echo "no Kaggle token"; exit 1; }
  kg internships_india jayaantanaath/internship-opportunities-in-india-2025 "MIT (scrape)" "Indian internship postings"
  kg hackathons_unstop alokgorithm/19000-global-hackathons-devpost-and-unstop "CC-BY-NC-SA-4.0" "Indian hackathon listings"
  kg upwork_jobs asaniczka/all-jobs-on-upwork-200k-plus "ODC-By (scrape; no redistribution)" "freelance gigs"
  for f in Teams TeamMemberships Competitions; do
    kg "meta_kaggle_$f" kaggle/meta-kaggle "Apache-2.0" "team composition + competitions" -f "$f.csv"
  done
  echo "--- done"; du -sh "$RAW"; grep -c . "$MAN"; exit 0
fi
hf nemotron_personas_in nvidia/Nemotron-Personas-India "CC-BY-4.0" "SevaSim profiles" \
   --include "data/en_IN-00000-of-00011.parquet" "data/en_IN-00001-of-00011.parquet" "README.md"
url onet31 https://www.onetcenter.org/dl_files/database/db_31_0_text.zip db_31_0_text.zip "CC-BY-4.0" "skill/occupation ontology"
hf techwolf_esco_norm TechWolf/Skill-normalisation-ESCO-graded "CC-BY-4.0" "ESCO skills + normalisation eval"
hf techwolf_extract_tech TechWolf/skill-extraction-tech "CC-BY-4.0" "skill extraction eval"
hf naukri_jobs muhammetakkurt/naukri-jobs-dataset "CC-BY-NC-4.0 (scrape; offline, no redistribution)" "Indian job descriptions"
hf india_salary HarshitKZ/india-salary-benchmarks-2026 "CC-BY-NC-4.0" "pay benchmarks"
hf resume_ats_pairs 0xnbk/resume-ats-score-v1-en "Apache-2.0" "ranker train/eval pairs (LLM labels)"
hf resume_rubric netsol/resume-score-details "cc (unspecified)" "rubric scoring template"
hf malt_matching MaltDataTeam/Freelancer-Project-Matching "ambiguous (internal eval only)" "graded brief-profile pairs"
hf resumes_pdf opensporks/resumes "CC0-1.0" "resume layouts for parser" --include "README.md" "Resume/*" "data/data/ACCOUNTANT/*" "data/data/INFORMATION-TECHNOLOGY/*"
hf resume_parser md-zain/resume-parser-dataset "none stated (internal eval only)" "parser eval targets" --include "curated/validation.jsonl" "curated/test.jsonl" "README.md"
url emscad https://huggingface.co/datasets/victor/real-or-fake-fake-jobposting-prediction/resolve/main/fake_job_postings.csv fake_job_postings.csv "CC0-1.0 (second-hand)" "Scam Shield baseline"
hf prompt_injections deepset/prompt-injections "Apache-2.0" "injection detector eval"
hf discrim_eval Anthropic/discrim-eval "CC-BY-4.0" "demographic-swap probe template"
url indian_names https://huggingface.co/datasets/shisha-07/Indian_Names_with_Gender_Dataset/resolve/main/Names_with_Gender_Labels_Dataset.csv names.csv "Apache-2.0" "name-swap probe (first names only)"
url gb_ind_adm2 https://www.geoboundaries.org/data/snapshots/1c423398df24ddf6e730b116567d2181c9782778d0459c3f3b76ca2f9f12b6bc/gbOpen/IND/ADM2/geoBoundaries-IND-ADM2_simplified.geojson ind_adm2_simplified.geojson "ODbL-1.0 (attribution, share-alike)" "district map"
hf devpost_events xenosaac/alphahack-devpost "CC-BY-4.0" "hackathon listings, criteria, team size" --include "events/*" "judges/*" "features/*" "LICENSE" "README.md"
hf coursera azrai99/coursera-course-dataset "Apache-2.0 (tag; scrape)" "course-to-skill mapping"
url nyc_volunteer "https://data.cityofnewyork.us/api/views/shpd-5q9m/rows.csv?accessType=DOWNLOAD" nyc_volunteer.csv "NYC Open Data terms (to confirm)" "volunteering schema"

echo "--- done"; du -sh "$RAW"; grep -c . "$MAN"
