# BimaSakhi architecture

One React app talks to one Django API on the same domain. Django also serves the built React files and the staff admin.

```
Insurance_Agent/
  backend/     Django API, agent, tests, committed data (backend/data/)
  frontend/    The web app, mobile first; src/shared/ holds API types, all interface text and formatting
  api/         Vercel entry point (one file)
  docs/        This file, brand sources (docs/brand/: logo, Sakhi, illustrations, photo credits)
  Dockerfile, vercel.json, .vercelignore, requirements.txt (points to backend/)
```

```
Phone browser
  React app (frontend/)  -- installed as a PWA, works offline for help text
      |  /api/*  JSON, NDJSON stream for chat, session cookie + CSRF
      v
Django (backend/, one process)
      |
      +--> PostgreSQL (data, chat history, claim documents, embeddings)
      +--> Groq, Gemini or another model through LiteLLM (intent, agent)
      +--> Sarvam / Bhashini (voice, translation)
      +--> Twilio / SMTP (claim messages)
```

## Layers

An app may import only from layers below it. `backend/tests/test_layers.py` fails if one does not.

```
portal      app start config, dashboard, staff analytics, demo data, check_ai
mcpserver   MCP endpoint (/mcp), OAuth 2.1 discovery and client registration, the tools it offers
evals       golden-set runs, LLM judge, quality summary and trace API
chatbot     the conversation: LangGraph agent, tools, chat API, history, guardrails, semantic cache, traces
assessment  first opinion on a claim: reads documents (with consent), finds clauses, applies the rules
knowledge   what can be searched: passages, policy PDFs, embeddings, pgvector, hybrid retriever
claims      all claim rules, documents, submission, notifications, the opinions' records
insurance   products, policies, recommendation rules, articles, FAQs, policy documents
accounts    sign in, profile, agents
speech      Bhashini -> Sarvam -> Edge, behind one interface
core        languages, model client (LiteLLM) and its router, roles (rbac), model-call telemetry, API auth, rate limits, serves React
```

## Rules the code follows

1. **Business rules live in services, not in views or prompts.** `claims/services.py` and `insurance/recommend.py` are called by both the API and the agent, so chat and web cannot disagree.
2. **The model never gets authority.** Tools are bound to the signed-in user, no tool can submit a claim, and amounts in answers are checked against tool results.
3. **React holds no secrets and no rules.** It shows what the API returns. Validation in the browser is for speed; the server decides.
4. **One origin.** Session cookies and CSRF instead of tokens in `localStorage`, so a script injection cannot steal a login. No CORS.
5. **Every outside service can fail.** Chat falls back to keywords, voice to the next provider and then the phone's own voice, the site to an offline page.

## Backend layout

| Path in `backend/` | Job |
| --- | --- |
| `config/` | Settings, root URLs, WSGI |
| `core/rest.py` | Session authentication that enforces CSRF for guests too, error format |
| `core/providers.py` | Finds the provider from the API key |
| `core/llm.py` | LiteLLM models with fallbacks, used by the agent and the document check |
| `core/spa.py` | Serves React and holds the React paths the backend links to |
| `<app>/serializers.py` | Input checks and output shape |
| `<app>/views.py` | Thin endpoints: check, call a service, return |
| `claims/services.py` | Draft, documents, checklist, submit |
| `insurance/recommend.py` | Eligibility and ranking |
| `chatbot/agent/` | Graph, prompts, tools, keyword fallback |
| `knowledge/` | Passages, ingest, policy PDFs, embeddings, pgvector, hybrid retriever, LangChain retriever |
| `assessment/` | Claim opinion: `engine.py`, its API view |
| `speech/services.py`, `speech/providers/` | Fallback order, one file per provider |
| `portal/staff.py` | Staff home page in the admin |
| `tests/` | Whole-site tests and helpers; each app also has its own `tests.py` |

## API

| Method and path | Who | Does |
| --- | --- | --- |
| GET `/api/config/` | all | Languages, greetings, limits; sets the CSRF cookie |
| GET `/api/me/` | all | Current user or null |
| POST `/api/auth/login/`, `register/`, `logout/` | all | Session sign in and out |
| PATCH `/api/me/profile/` | user | Profile |
| GET `/api/dashboard/` | user | Policies, claims, nearby agents |
| GET `/api/products/`, `/api/products/<id>/`, `.../audio/` | all | Catalogue, translated text, audio |
| POST `/api/products/<id>/buy/`, `.../callback/` | user | Application, agent call-back |
| GET `/api/knowledge/`, `/api/agents/` | all | FAQs and articles, agents |
| GET `/api/policy-documents/` | all | The documents the assistant can search |
| GET `/api/claim-guides/<type>/` | all | Steps and documents |
| GET, POST `/api/claims/` | user | List, start a draft |
| GET, PATCH `/api/claims/<id>/` | owner | Read, edit a draft |
| POST `/api/claims/<id>/documents/`, `submit/` | owner | Upload, submit |
| GET, DELETE `/api/claim-documents/<id>/` | owner (GET: claims officers too) | File |
| POST `/api/chat/messages/` | all | One turn, streamed as NDJSON |
| GET `/api/chat/history/`, POST `/api/chat/reset/`, `/api/language/` | all | Conversation and language |
| POST `/api/speech/transcribe/`, `synthesize/` | all | Voice |
| POST `/api/chat/feedback/` | all (own conversation) | 👍/👎 on an answer |
| GET `/api/evals/summary/`, `/api/evals/traces/` | analyst, admin | Quality over time, recent traces |
| POST `/mcp` | OAuth token | MCP tools |

## Frontend layout

Phone-shaped everywhere: a slim top bar, the page, and a bottom bar with Sakhi in the middle. On a laptop the same
column sits in the centre, so a demo looks the same on any screen.

| Path | Job |
| --- | --- |
| `src/api/` | Fetch client (CSRF, errors) and TanStack Query hooks |
| `src/app/` | Router, layout, theme (light, dark, system), language sheet, app state |
| `src/lib/` | Voice (recording, playback, language detection), image shrinking, preferences |
| `src/ui/` | Small shared pieces and the photo for each kind of insurance |
| `src/shared/` | API types, interface text (`locales/`), formatting, the chat stream reader |
| `src/features/home/` | Sakhi's introduction, kinds of cover, my policies |
| `src/features/policies/` | Real policies, a policy with its summary, audio in any language and PDFs |
| `src/features/sakhi/` | Chat, and the hands-free call (`useVoiceCall.ts`, `CallScreen.tsx`) |
| `src/features/account/` | Sign in, my cover and policies, renewal, settings |
| `src/features/claims/` | My claims, a new claim, the checklist shared by chat and the claim page |
| `src/features/plans/` | A plan this site sells, and applying for it |

Colours are CSS variables in `src/styles.css`, switched by the `dark` class; Tailwind reads them through `@theme inline`.
Server data lives in TanStack Query. App-wide state is only the language, the user and the theme.

## The voice call

`useVoiceCall` keeps the microphone open for the whole call and measures its loudness each frame. A turn ends after
1.3 seconds of quiet that follows speech; eight silent seconds pause the call. The recording becomes 16 kHz WAV in the
browser and goes to `/api/speech/transcribe/` with `language=auto`: Groq's Whisper names the language, Bhashini (or
Sarvam) writes the words, and the script of those words has the last say. The answer is spoken through one audio
element that the first tap unlocked, because phones block sound a page did not start from a tap.

## One chat turn

1. React posts the message and reads the stream line by line, showing progress.
2. **Input guardrail** (`chatbot/guardrails.py`, plain code): Aadhaar (Verhoeff checksum), PAN, card numbers (Luhn),
   bank accounts and OTP/PIN/CVV are removed before any model, translator or database sees them. Attempts to change
   the rules or read the hidden instructions (English, Hindi, Marathi, Hinglish, and the English translation) are
   answered with a fixed refusal; no model runs.
3. `understand` returns intent, language and an English query. For general questions (INFO, GENERAL) it first looks
   in the **semantic cache** (`chatbot/cache.py`): same language, intent and product type, the same knowledge-base
   version, not expired, and an embedding cosine of at least 0.93. Only answers given to guests are stored, so no
   personal answer is ever served to someone else.
4. `agent` calls tools, reads results, and may search again.
5. `verify` checks amounts, then the **output guardrail** removes any personal number, internal marker or text from
   the hidden instructions.
6. **Trace** (`chatbot.TurnTrace`): one row per answer with every model call (step, model, ms, tokens, error, from
   `core/telemetry.py`), cache result, guardrail flags, sources and the evidence the answer was built from.
   `judge_turns` later adds faithfulness and relevance scores from an LLM judge; the 👍/👎 under each answer adds the
   customer's rating (`POST /api/chat/feedback/`).
7. React shows the text, the cards (policies, claim checklist, agents), and speaks it.

## Model router

`core/llm.py` puts the configured models in order (Groq first, then Gemini and the others). A model that timed out or
whose service was unavailable is skipped for a cooldown, so customers do not each wait 30 seconds for it; a rate
limit only makes the router wait briefly for the best model. LiteLLM's fallbacks handle the rest.

## Search

On PostgreSQL both halves of hybrid search run in the database: full-text search on a stored, title-weighted tsvector
with a GIN index (`knowledge/0002_fulltext`), scored BM25-style (each word weighted by how rare it is, synonyms at 0.3),
and pgvector nearest neighbours. The two rankings are fused with reciprocal rank fusion. Nothing is loaded into memory,
so a cold serverless start is about 4 seconds instead of 26. SQLite (development and tests) uses the in-memory BM25
index. `SEARCH_IN_DATABASE=False` switches PostgreSQL to the in-memory path too. On the 40 test questions: answer in
the first passage 65% (both paths), in the first five 88% (database) and 92% (memory).

## Roles and access

Roles are Django groups (`core/rbac.py`, created by `accounts/0004_roles`): `customer`, `agent`, `claims_officer`,
`analyst`, `admin`. Code asks `can(user, "claims.view_all")`, never `is_staff`. `grant_role` assigns them.

## MCP server

`POST /mcp` speaks MCP over Streamable HTTP, stateless and JSON only, so it runs on serverless hosts. Each call needs
an OAuth 2.1 access token from django-oauth-toolkit (authorization code with PKCE S256). Clients discover the server
from `/.well-known/oauth-protected-resource` (RFC 9728) and `/.well-known/oauth-authorization-server` (RFC 8414) and
register themselves at `/o/register/` (RFC 7591). A tool is listed and callable only when the token has its scope
and the user has its role. Browser origins other than the site are refused, and calls are rate limited per user.

## Evals

`data/evals/golden.jsonl` holds the fixed questions with what a good answer must contain, must not contain, cite, or
which guardrail must fire. `run_evals` sends each through the whole pipeline (no cache), stores an `EvalRun` and an
`EvalResult` per case with its trace, and can fail a deploy with `--min-pass`.

## Slow networks (2G, 3G, patchy 4G)

The site is a progressive web app: Android offers to install it (the Install button in the top bar), and
`public/sw.js` keeps it usable on a weak signal.

| What | How it is fetched |
| --- | --- |
| The app (`index.html`) | Network if it answers within 3.5 seconds, else the saved copy |
| Built files, fonts, pictures | Saved on first use; their names change when their content does |
| Settings, interface text, real policies, plans | Saved copy at once, refreshed in the background |
| Policy audio already heard | Saved (last 40) |
| Account, my policies, claims, chat | Always the network, never saved: a shared phone must not show them to the next person |

Photos are WebP in two sizes (about 10 KB for a tile, 40 KB for a header), fonts are two weights, and each screen is
its own file. On emulated Fast 3G the home screen is ready in about 5 seconds on a first visit and 2.4 on later ones.
Offline, the app opens as a guest with the pages already seen and a slim "No internet" line.

## Other clients

The API also accepts token sign-in (`X-BimaSakhi-Client` and `Authorization: Token ...`, in `core/app_client.py`) for
clients other than the website, at `/api/v1/`. Those clients may send M4A or WebM; `speech/audio.py` converts it with
PyAV when `requirements-dev.txt` is installed.

## Real policies

`insurance/catalog.py` groups the library's documents into policies (a wording and its brochure become one policy).
`summarize_policies` asks the model for a plain summary using only that policy's own passages, then Bhashini translates
it into every language; the files are in `backend/data/policy_summaries/`. `/api/real-policies/<id>/audio/?lang=` reads
the summary aloud in that language.

## Policy documents

`backend/data/policy_documents.json` lists each PDF with its publisher, product number, official link, download link and checksum. `load_policies` downloads a file only if its checksum matches, removes headers and footers, cuts the text into passages of about 1,100 characters that remember their page, and stores them as `KnowledgeChunk` rows of type `policy`. The PDFs are not in git: they belong to their publishers.

`search_policies` ranks passages with BM25 and synonyms, at most two per document. It is separate from `search_knowledge`, so 5,800 policy passages do not bury the site's own plans. `evaluate_search` asks the questions in `data/search_questions.json`.

To add a document, add an entry to the JSON file and run `load_policies`. To check for newer versions, compare the product number (UIN) with the insurer's site.

## Deployment

**Vercel.** `vercel.json` runs `npm run build` and serves `frontend/dist` as static files; `/api`, `/admin` and
`/accounts`, `/o`, `/.well-known` and `/mcp` go to `api/index.py`, one Python function running Django. `.vercelignore` keeps secrets, local
environments and the policy PDFs out of the upload. Uploads land in `/tmp`, which is wiped between requests.

**Containers.** The `Dockerfile` builds both parts into one image for Render, Railway, Fly or any container host;
Django serves the web app through WhiteNoise (hashed assets cached for a year, `index.html` never).
