# BimaSakhi

Sakhi is an insurance friend you talk to. A mobile-first web app for rural India: real policies explained and read aloud
in 23 Indian languages, claims guided end to end, and a hands-free voice call that hears your language by itself.
React 19 on a Django 6.1 API, with an agentic RAG assistant on LangGraph and any model through LiteLLM.
The design is in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## What it does

- **Talk to Sakhi.** Tap once and speak. She notices when you stop, works out your language from your voice, answers
  aloud and listens again. Everything said is written down, with links, policy cards and the original PDFs.
- **Real policies, in your language.** 64 policies of insurers and government schemes (PMSBY, PMJJBY, PMFBY,
  Arogya Sanjeevani, cattle, crop, home, vehicle), each with a plain summary and the original papers.
  Bhashini translates the summary and reads it aloud in any language that has a voice.
- **Answers from the documents.** Hybrid search (keywords plus pgvector) over the policy PDFs and the site's guides.
  Every fact names the insurer and the page. Amounts are checked against the sources before an answer is sent.
- **Claims end to end.** Sakhi finds the policy, asks for the date, amount and story, shows what papers are missing,
  gives a first opinion with the clause from the policy wording, and leaves the decision to a person.
- **Your policies.** Days left, renewal and the nominee, by button or by voice. Every change is read back and waits
  for a yes, which the server checks itself.
- **Light and dark.** A clean white look, and a warm charcoal dark mode.
- **Built for production.** Guardrails remove Aadhaar, PAN, card and bank numbers and refuse prompt injection before
  any model sees a message. A semantic cache answers repeated general questions without calling a model. Every answer
  is traced (models, tokens, latency, sources, guardrail flags) and can be scored by an LLM judge and by the customer's
  thumbs up or down. Roles decide who sees what. An OAuth 2.1 protected MCP server lets Claude and other AI clients use
  Sakhi's tools. If a model provider is slow or down, the router skips it for a while.

## Layout

| Folder | Holds |
| --- | --- |
| `frontend/` | The web app (Vite, React 19, Tailwind 4). `src/features/` has one folder per screen |
| `frontend/src/shared/` | API types, all interface text (`locales/`), formatting, the chat stream reader |
| `frontend/public/img/` | Sakhi and the photos; sources in [docs/brand/PHOTOS.md](docs/brand/PHOTOS.md) |
| `backend/` | Django. Apps from lowest layer to highest: `core`, `speech`, `accounts`, `insurance`, `claims`, `knowledge`, `assessment`, `chatbot`, `evals`, `mcpserver`, `portal` |
| `backend/data/` | Committed data: policy list, plan wordings, policy summaries, machine-translated text |
| `api/index.py` | Vercel's entry to Django |
| `docs/` | Architecture, brand sources (logo, Sakhi, photo credits) |

## Run it

Needs Python 3.12 and Node 22.12 or newer.

```
python -m venv .venv
.venv\Scripts\activate
pip install -r backend/requirements-dev.txt
copy .env.example .env                    # add your keys
cd backend
python manage.py migrate
python manage.py seed_data --demo-user    # login: demo / demo12345 (local only)
python manage.py ingest_knowledge         # builds the knowledge base
python manage.py load_policies            # downloads the policy PDFs and indexes them
python manage.py runserver
```

In a second terminal:

```
cd frontend
npm install
npm run dev                               # open http://localhost:5173
```

To try it on a phone on the same Wi-Fi, run `npm run dev -- --host` and open the address it prints. The microphone
needs HTTPS on a phone, so the voice call works on the deployed site, or on `localhost` on the computer itself.

### Data commands

```
python manage.py summarize_policies       # plain summaries of every policy, then Bhashini translations
python manage.py translate_interface      # machine-translates new interface text into the other 20 languages
python manage.py name_policies            # writes policy names in each language's script
python manage.py evaluate_search          # measures search quality
python manage.py check_ai                 # one live call per key
```

### Quality and access commands

```
python manage.py run_evals --judge --pause 4   # the golden questions in data/evals/golden.jsonl, stored per run
python manage.py run_evals --min-pass 0.8      # fails under 80%, so it can gate a deploy
python manage.py judge_turns --limit 50        # LLM judge scores recent real answers (run it on a schedule)
python manage.py grant_role alice claims_officer   # roles: customer, agent, claims_officer, analyst, admin
```

Staff with the `analyst` or `admin` role see `/api/evals/summary/` and `/api/evals/traces/`.

### Connect an AI client over MCP

The MCP endpoint is `https://<your site>/mcp` (Streamable HTTP). A client such as Claude finds everything else itself:
it reads `/.well-known/oauth-protected-resource`, registers at `/o/register/`, and sends you to `/o/authorize/` to sign
in and approve. PKCE is required. Scopes: `knowledge:read` (search documents and policies), `chat` (ask Sakhi),
`policies:read` and `claims:read` (your own), `claims:review` (claims officers) and `evals:read` (analysts). A tool
needs both its scope and, for staff tools, the right role.

### Tests

```
cd backend && python manage.py test       # in-memory SQLite, no network
cd frontend && npm test && npm run build
```

## Deploy to Vercel

`vercel.json` builds the web app as static files and runs Django as one Python function for `/api`, `/admin` and
`/accounts`. Add the variables from `.env.example` in the Vercel project (with `DEBUG=False` and a
`DJANGO_SECRET_KEY`), then:

```
vercel            # a preview deployment
vercel --prod     # production
```

The database must already be migrated and indexed (run the commands above against the production `DATABASE_URL`).

## Before real customers

- Have an insurer confirm claim steps and documents, and native speakers check every language.
- Have someone check the policy summaries against the PDFs: an AI wrote them from the documents.
- Uploaded claim papers need object storage (S3, R2, Vercel Blob): Vercel's disk is wiped between requests.
- Use a shared cache (Redis) so rate limits and the audio cache work across instances.
- Aadhaar and PAN are plain text in `Profile`: encrypt or remove them. Remove the demo login.
- Run `judge_turns` on a schedule (a Vercel cron or any scheduler) so real answers keep being scored, and run
  `run_evals --min-pass` before each deploy.
- Give staff roles with `grant_role`; plain `is_staff` no longer opens claim papers.
