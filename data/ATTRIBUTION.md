# Data sources and attribution

Raw data lives only on the build box (`~/sevasetu/data/raw`), fetched by `scripts/fetch_datasets.sh`.
`manifest.jsonl` records every dataset's source, licence, size, checksum and retrieval date (the Terms Ledger seed).
Scraped sources are used offline, non-commercially, for evaluation only, and are never redistributed.

Required notices:
- This service uses the ESCO classification of the European Commission. (ESCO, once downloaded)
- O*NET 31.0 Database by the U.S. Department of Labor, Employment and Training Administration (USDOL/ETA), CC BY 4.0.
- NVIDIA Nemotron-Personas-India, CC BY 4.0.
- District boundaries: geoBoundaries (gbOpen IND ADM2), ODbL 1.0.
- Hackathon data: alphahack-devpost (CC BY 4.0); 19000 Global Hackathons (CC BY-NC-SA 4.0).
- Meta Kaggle (Apache 2.0).
