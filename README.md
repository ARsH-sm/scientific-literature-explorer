# Scientific Literature Explorer

Search OpenAlex, chart matching publications by year, and read a source-linked summary of retrieved abstracts. **Streamlit and the CLI both call LangGraph Agent Server over HTTP.** Neither client runs a second copy of the graph.

## Run locally (Windows PowerShell)

Install Python 3.11, then open PowerShell in the project root. These commands do not require activation or a change to PowerShell's execution policy.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe -m pytest -q
```

**Terminal 1 — start Agent Server** (keep it running):

```powershell
$env:PYTHONUTF8 = '1'
.\.venv\Scripts\langgraph.exe dev --no-browser --no-reload
```

**Terminal 2 — verify and launch the clients:**

```powershell
Invoke-RestMethod http://127.0.0.1:2024/ok
.\.venv\Scripts\python.exe demo.py
# Optional: exercise the actual dashboard Search handler against Agent Server
.\.venv\Scripts\python.exe -m tests.dashboard_smoke
# Optional: also run the potato query against live OpenAlex
.\.venv\Scripts\python.exe demo.py --live
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Open <http://localhost:8501>. **Offline Demo** still uses Agent Server but never calls OpenAlex or Gemini. The only populated fixture query is `potato leaf disease detection`; other topics return empty fixture results. Fixture links jump to synthetic records in the dashboard; the CLI prints Markdown citations. Live Search never silently switches to fixture data.

### Configuration

| Setting | Where to set it | Purpose |
| --- | --- | --- |
| `OPENALEX_API_KEY` | Agent Server environment or local `.env` | Optional for basic requests; recommended for a separate usage budget. |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | Agent Server environment or local `.env` | Optional. Without a key, Live Search uses extractive summaries. The default model is `gemini-2.5-flash`. |
| `LANGGRAPH_SERVER_URL` | Client environment, `.env` or Streamlit secrets | Defaults to `http://127.0.0.1:2024`. |
| `LANGGRAPH_SERVER_API_KEY` | Client environment, `.env` or Streamlit secrets | Leave blank locally; use a LangSmith API key for an authenticated hosted endpoint. |
| `LANGSMITH_API_KEY` | Local tooling `.env` | Separate LangSmith credential for account-connected features/deployment. Not an OpenAlex or Gemini key. |

The versions in `requirements-dev.txt` were verified locally without a LangSmith key. LangSmith sign-in is separate from running the local fixture demo.

Local clients and the server can also read top-level keys from `.streamlit/secrets.toml` **on their own machine**. A hosted Streamlit secret does not reach a separate hosted Agent Server: configure provider keys on the Agent Server itself. Keep both local secret files out of Git. Restart processes after editing settings.

### Studio inspection

Sign in to LangSmith if prompted and open [Studio connected to localhost](https://smith.langchain.com/studio/?baseUrl=http://127.0.0.1:2024). Select `literature_explorer`, start a Studio thread, and submit `{"topic":"potato leaf disease detection","start_year":2020,"end_year":2025,"mode":"fixture"}`. Inspect the graph and node output, including the final `activity` state. The CLI uses threadless runs; run the sample inside Studio to see a Studio thread history. If your browser blocks access to localhost, use the dashboard Activity panel or the server's [local API docs](http://127.0.0.1:2024/docs).

## How the graph works

```mermaid
flowchart TD
    S([START]) --> R[retrieve_papers]
    R --> T[analyze_trends]
    T --> C[choose_summary_path]
    C -->|Abstracts, no key or fixture| E[extractive_summary]
    C -->|Abstracts and Gemini key in Live Search| G[gemini_summary]
    C -->|No usable abstracts| K[skip_summary]
    G -->|Error or invalid citations| E
    G -->|Valid cited findings| X([END])
    E --> X
    K --> X
```

**State** is a typed dictionary of query inputs, papers, yearly counts, per-request status, findings, source IDs, and activity. **Nodes** read it and return updates. Fixed **edges** order the two requests; conditional edges use the summary decision and optional Gemini fallback. `langgraph.json` registers `workflow.py:graph` as `literature_explorer`.

The chart counts all indexed **matches**, not the ten retrieved records or all publications on the topic. The extractive branch ranks verbatim abstract sentences by topic-word overlap and selects up to three from different papers. Gemini gets up to six numbered abstracts; IDs are checked against that subset, but a valid citation ID does not prove a claim is supported. Neither method replaces reading the papers.

Official references: [Agent Server local development](https://docs.langchain.com/langsmith/local-server), [CLI](https://docs.langchain.com/langsmith/cli), [OpenAlex search](https://help.openalex.org/api/searching/), [grouping](https://help.openalex.org/api/grouping/), [authentication](https://help.openalex.org/api/authentication/).

## Hosted deployment (account owner steps)

1. Sign in to GitHub, create an empty repository named `scientific-literature-explorer`, and push the project from PowerShell. Review the staged files before committing; `.env`, `.venv`, and `.streamlit/secrets.toml` should not appear.

   ```powershell
   git init -b main
   git add .
   git status --short
   git commit -m "Build Scientific Literature Explorer"
   git remote add origin https://github.com/YOUR-ACCOUNT/scientific-literature-explorer.git
   git push -u origin main
   ```

   In [LangSmith](https://smith.langchain.com), use a workspace with Agent Server deployment access (see [Cloud setup and plan requirements](https://docs.langchain.com/langsmith/deploy-to-cloud)). Open **Agent Servers**, create a deployment from the GitHub repo and `main` branch, and set the configuration path to `langgraph.json`. Set any `OPENALEX_API_KEY`, `GEMINI_API_KEY`, and `GEMINI_MODEL` in the deployment's environment. Publish after reviewing any costs.
2. Once ready, copy the Agent Server URL. Set `LANGGRAPH_SERVER_URL` and `LANGGRAPH_SERVER_API_KEY` in the ignored local `.env`, then run `.\.venv\Scripts\python.exe demo.py`. A passing run verifies the hosted graph; a healthy server alone does not.
3. In [Streamlit Community Cloud](https://share.streamlit.io), create an app from the same GitHub repo/branch with main file **`app.py`** and Python **3.11**. In Advanced settings → Secrets, add:

   ```toml
   LANGGRAPH_SERVER_URL = "https://your-agent-server-url"
   LANGGRAPH_SERVER_API_KEY = "your-langsmith-api-key"
   ```

   Open the deployed dashboard and run the Offline Demo sample. Do not set the hosted URL to `localhost`. Restrict dashboard access when using paid provider credentials: visitors to a public dashboard can use the configured backend through its Search button. Do not expose `langgraph dev` as a public production server.

## Two-minute viva

1. **0:00–0:20** — Show Agent Server running and `langgraph.json`; explain that both clients make an SDK call to the same compiled graph.
2. **0:20–1:00** — Click **Load sample query**, then **Search**. Point out the synthetic chart and papers, click reference `[1]`, and show `extractive_summary` and “No LLM call” in Workflow Activity.
3. **1:00–1:30** — Change the topic to `zzzxqv-no-matching-paper-9837` and click **Search**. Explain why `skip_summary` ran, and why a successful zero result is not the same as a provider failure.
4. **1:30–2:00** — Explain the separate OpenAlex group query and how Gemini citation validation conditionally falls back to extraction. Use `demo.py --live` only if the network is available.

**Résumé bullet:** Built a Python research dashboard backed by LangGraph Agent Server, integrating OpenAlex publication trends, cited abstract summaries, and reproducible offline workflow demos.

## Verified locally

- `pytest -q`: 22 passed, including Gemini routing and fallback with mocked responses.
- Agent Server demo: the potato fixture returned 3 papers, 80 synthetic matches, and 2 cited excerpts; the nonsense query returned six zero-count years and ran `skip_summary` without any LLM call.
- Streamlit health check and AppTest passed. AppTest exercised both server-backed searches and the unavailable-server message.
- Keyless live OpenAlex smoke test on December 11, 2026: 10 ranked papers, 6 year buckets (`4609, 5451, 6319, 7257, 8123, 9388`), and 3 cited excerpts through Agent Server. These counts can change as OpenAlex updates.
- The CLI validated `langgraph.json` and generated the Agent Server Dockerfile. The image was not built. Live Gemini, browser-based Studio, and hosted deployments have not been verified.
