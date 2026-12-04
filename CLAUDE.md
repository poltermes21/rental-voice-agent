# CLAUDE.md — bcn-rental-voice-agent

Context for Claude Code. Read this first, then `ROADMAP.md` to see which step we're on.

## What we're building
A **voice intake agent for a Barcelona rental agency**. People who saw a listing call (in the browser, over WebRTC), and the agent:
1. **Identifies the listing** from a vague description ("the 2-bed in Gràcia with a terrace, around €1,400").
2. **Answers questions** about that listing and about the agency (fees, deposit, documents, process).
3. **Qualifies the caller** against the listing's requirements, asking knockout questions first.
4. **Books a viewing** with a sales agent, or **offers eligible alternatives** if the flat is taken or the caller doesn't qualify. The lead is never simply lost.

Portfolio project by Pol (data engineer). The goal is to show a solid multi-agent + RAG + voice architecture with real engineering trade-offs and measured results. The voice agent speaks **Spanish** (including the agency documents it answers from). Code, comments and docs: **English**. Pol may talk to you in Spanish or Catalan.

## Architecture (decided)
- **Talker agent**: small, fast LLM that holds the conversation. It never blocks: it uses fillers ("one moment, let me check") while the worker runs.
- **Worker agent**: stronger LLM with tools: find listing, answer from docs, eligibility check, alternatives, availability, hold and booking, customer profile.
- **Protocol**: talker ↔ worker messages through an in-process queue (task requested, progress, needs_info, result, error), copied to a Supabase table as an inspectable event log without personal data. Realtime could replace the queue if they ever run apart. For now the talker is rule based and only says fixed phrases or the worker's words.
- **Channel-agnostic backend**: the worker's tools and the booking API are plain functions/endpoints. Voice is the first channel; a web form could call the same API later.
- **Deterministic rules live in code, not in the LLM**: eligibility, availability, holds, booking. The LLM only talks and decides which tool to call.

## Where RAG is used (and where it is not)
- **Identify the listing**: SQL filters (neighbourhood, price range, bedrooms) and then vector similarity on `description`. If two candidates are close, the agent asks ("the one on Carrer de Verdi or Torrent de l'Olla?").
- **Agency questions**: chunked agency documents (fees, deposit, required documents, process, visit policy), retrieved by similarity.
- **Not RAG**: once the listing is identified, its full record goes into context. Alternatives are SQL filters + eligibility + geo distance, optionally re-ranked by description similarity. Compare both in the eval.

## Data (done)
`data/listings_final.csv`: **1,974 rental listings** in Barcelona (2,000 sampled, minus 26 with no geocodable street). Semi-synthetic, with documented provenance:
- **Real (idealista18, ODbL, 2018)**: coordinates (approximate), neighbourhood, area, bedrooms, bathrooms, features (terrace, lift, AC, parking…), floor, condition, distance to metro/centre.
- **Derived**: `monthly_rent_eur` = area × district €/m² (Idealista asking rents, Nov 2026) × neighbourhood factor × size/feature adjustments × noise, rounded to €25.
- **Geocoded**: street, number, postcode from OpenStreetMap; floor and door synthetic where missing. Full `address` is unique.
- **Synthetic**: furnished, pets_allowed, smoking_allowed, available_from, min_stay_months, max_occupants, min_income_ratio, accepted_contract_types, deposit_months (always 1), extra_guarantee_months (0–2), utilities_included, status (available / reserved / rented).
- **LLM-generated**: `title`, `description`, `tone`. Built only from each listing's fields and validated against them.

Nullable fields mean "not stated in the ad". Never invent a value for them: the agent says it doesn't know and offers to check with the agent.

Key columns: `listing_id` (BCN-0001…), `status`, `address`, `street`, `neighborhood`, `district`, `latitude`, `longitude`, `monthly_rent_eur`, `area_m2`, `bedrooms`, `bathrooms`, `has_*` flags, `furnished`, `pets_allowed`, `min_income_ratio`, `accepted_contract_types` (pipe-separated), `available_from`, `title`, `description`.

## Business rules
- **Rentals only** (sales come later). Barcelona, Spain.
- **Legal (Ley 12/2023, LAU)**: agency and contract-formalisation fees are paid by the landlord, never the tenant. Legal deposit is 1 month; extra guarantee at most 2 months. The agency docs and the agent's answers must respect this.
- **Eligibility** is per listing: income ≥ `min_income_ratio` × rent, contract type in `accepted_contract_types`, pets, occupants ≤ `max_occupants`, move-in date ≥ `available_from`. Function returns `eligible` / `not_eligible` + reasons / `missing_info` + fields. `hold_slot` calls it and refuses if not eligible, whatever the channel.
- **Never** filter or judge on personal characteristics (nationality, age, origin, etc.): only solvency and rental conditions. That would be discrimination and is illegal.
- **Qualification order**: quick, non-intrusive knockouts first (move-in date, number of people, pets), then contract type, income last. Stop at the first knockout, explain kindly, and offer to find alternatives, completing the profile only if the caller wants that.
- Before asking about income, say briefly what it's used for (GDPR).

## Calendar & booking (design)
- Sales agents with weekly shifts and time off; visits are fixed-length slots (≈30 min).
- `visits` table with a Postgres **exclusion constraint** on (agent, time range) for active statuses, so double booking is impossible even with concurrent calls.
- **Holds**: when the agent offers a slot, the worker creates a `held` visit that expires after ~5 min. Confirm turns it `confirmed`; expired holds are ignored.
- Availability is computed (shifts − visits), never maintained by hand. Offer only 2–3 options on a call. There is a minimum booking lead time per agency.
- `CalendarProvider` interface (`get_availability`, `hold_slot`, `confirm_booking`, `cancel`, `reschedule`) with a Supabase implementation. Google Calendar could be another implementation later.

## Stack
- Python 3.11+, Supabase (Postgres + pgvector, PostGIS for distances), free tiers only.
- Voice: browser WebRTC via an open-source framework (Pipecat or LiveKit Agents).
- **Open decisions: ask Pol before choosing**: voice framework, STT, TTS, talker and worker LLMs, embedding model.

## How we work
- One step of `ROADMAP.md` at a time, in order. A step is done only when it works and is tested; show Pol how to run the check.
- Keep `ROADMAP.md` current: mark a step `[~]` when you start it and `[x]` when Pol has confirmed the check passes, and add a one-line note (date, what was built, how to verify). If a step needs splitting or a new step appears, propose it to Pol before adding it.
- Small, reviewable changes. Propose a plan first for anything spanning several files or changing the schema.
- Schema changes go in SQL migrations (`supabase/migrations/`), never ad hoc in the dashboard.
- **`data/` is git-ignored and never pushed to GitHub** (the dataset stays local). Never `git add` anything under it.
- Secrets only in `.env` (git-ignored); keep `.env.example` up to date. Never print or commit keys.
- Tests with pytest for rules and tools (eligibility, availability, holds, retrieval). Evaluate LLM behaviour with scripted conversations, not just unit tests.
- Measure what we claim: retrieval quality, routing/flow accuracy, latency per turn, task success. Results go in the README.
- **Commits**: Conventional Commits, `type: brief comment` in lowercase imperative (e.g. `feat: add listings migration`). Types: `feat`, `fix`, `chore`, `docs`, `ci`, `test`, `refactor`, `perf`, `build`. **Always ask Pol before making a commit** (show the message first). Messages describe the code change only, never roadmap progress ("step done"). **No trailers**: never add `Co-Authored-By` or any other attribution line to commits (or PR descriptions).
- Pol prefers concise answers and making minor edits himself. Point out what to change rather than regenerating whole files.

## Steps and status
See **`ROADMAP.md`**: the ordered list of steps with their status. It's the single source of truth for what is done and what comes next.