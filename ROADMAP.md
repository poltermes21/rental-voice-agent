# Roadmap

Status: `[ ]` to do · `[~]` in progress · `[x]` done (checked by Pol).
Work one step at a time, in order. When a step is done, add a one-line note under it: date, what was built, how to verify.

## Done before the repo
- [x] Scope and architecture decided (see CLAUDE.md)
- [x] Data: `data/listings_final.csv`, 1,974 listings with rent, address and description

## Milestone 1 — Data + RAG (text only)
- [x] 0. `CLAUDE.md` and `ROADMAP.md` in the repo
  - 2026-12-02: both files committed. Verify: `git log --stat`.
- [x] 1. Repo structure, `.env.example`, Supabase project with pgvector and PostGIS
  - 2026-12-02: scaffold, `0001_extensions.sql`, Session pooler connection (direct is IPv6-only). Verify: `python scripts/setup/check_db.py` prints `vector` and `postgis` versions.
- [x] 2. `listings` table (migration) + load `listings_final.csv`
  - 2026-12-02: `0002_listings.sql` (typed columns, PostGIS `geog`, RLS on) + `scripts/setup/load_listings.py` (idempotent upsert). Verify: run the script, expect 1974 rows (1689 available / 152 reserved / 133 rented).
- [x] 3. Embed descriptions + vector index
  - 2026-12-02: `0003_listing_embeddings.sql` (vector(1536), HNSW cosine), `text-embedding-3-small`, `scripts/setup/embed_listings.py`. Verify: `python scripts/try/find_listing.py --zone gracia --description "bright flat with a terrace"` returns Gràcia listings.
- [x] 4. Agency documents (fees, deposit, required documents, process, visit policy, FAQ), chunked and embedded
  - 2026-12-03: PDF loader, structure-aware chunking, `0004_agency_doc_chunks.sql`, synced ingestion (hash, removals). Verify: `pytest`, `python scripts/setup/ingest_agency_docs.py`, `python scripts/try/search_agency_docs.py "who pays the agency fees?"`.
- [x] 5. Tool `find_listing`: SQL filters + similarity, returns top candidates
  - 2026-12-03: zone resolver, filters + scoring over mentioned items, relaxation. Verify: `pytest`, `python scripts/try/find_listing.py --zone gracia --bedrooms 2 --rent 1400 --feature has_terrace`.
- [x] 6. Tools `find_alternatives` (SQL + eligibility + distance, optional re-rank) and `search_agency_docs`
  - 2026-12-03: eligibility rules, alternatives (widening, annotated eligibility), docs search with distance cutoff. Verify: `pytest`, `python scripts/try/find_alternatives.py BCN-0001 --pets --income 3000`.
- [x] 7. Retrieval evaluation set + metrics (identification accuracy, docs answer quality)
  - 2026-12-03: generated eval set, metrics, thresholds tuned (0.12 identification, 0.70 docs). Verify: `python scripts/eval/run_retrieval_eval.py`; results and limits in README.
- [x] 8. Voice latency spike: STT → LLM → TTS in the browser, throwaway, measure time per turn
  - 2026-12-04: Pipecat + Deepgram (Spanish, dynamic keyterms) + gpt-4.1-mini, median 1.6 s per turn. Spike code removed afterwards; results in README.
  - Pending from the switch to Spanish: redo the retrieval evaluation and thresholds (README figures are English).

## Milestone 2 — Booking backend
- [x] 9. Schema: agencies, sales agents, shifts, time off, visits (exclusion constraint), holds
  - 2026-12-04: `0005_booking.sql` (holds are `visits` rows; no overlap per agent or listing; 3 test agents). Verify: `python scripts/setup/check_booking.py`, all lines `ok`.
- [x] 10. `lead_profile` + eligibility function (eligible / not_eligible + reasons / missing_info)
  - 2026-12-04: eligibility (`tools/eligibility.py`, done in step 6), `0006_leads.sql` and `tools/leads.py` (stored only when booking). Verify: `pytest`, `python scripts/setup/check_leads.py`.
- [x] 11. Booking API: `get_availability`, `hold_slot`, `confirm_booking`, `cancel`, `reschedule`
  - 2026-12-04: `tools/booking.py` (CalendarProvider) + Postgres repository; public holidays not handled. Verify: `pytest`, `python scripts/setup/check_calendar.py`.

## Milestone 3 — Agents in text
- [~] 12. Worker agent with all tools, tested by text
  - 2026-12-04: built (`agent/`, `tools/streets.py`). Verify: `pytest`, `python scripts/eval/run_conversations.py`, `python scripts/try/chat.py`.
  - Zones: unknown → ask the caller to repeat; `zone_to_confirm` set → confirm the name before going on.
  - Streets: match by resemblance (`match_street`) and confirm; never insist more than twice.
- [~] 13. Talker ↔ worker protocol over an in-process queue, logged to a Supabase table
  - 2026-12-04: rule-based talker for now; a small talker model is to be chosen before voice.
- [ ] 14. Full flow by text: identify → answer → qualify → book or offer alternatives

## Milestone 4 — Voice
- [ ] 15. Voice in the browser: fillers while the worker runs, interruptions, transcription errors
  - STT keyterms: hard zone names always; when a zone is heard, add its streets as bare names (Deepgram allows about 500 tokens; updating them reconnects).

## Milestone 5 — Evaluation and delivery
- [ ] 16. Evaluation: flow/routing accuracy, retrieval, latency per turn, task success on scripted calls
- [ ] 17. README with results + demo video

## Later (optional)
- [ ] Web form + map using the same backend
- [ ] English version of the voice agent (Spanish is the main one)
- [ ] Sale listings
- [ ] Multiple agencies (add `agency_id` to the operational tables)
- [ ] Incremental ingestion of new listings