# Meeting Agent

AI-powered meeting transcript analyzer for **MS Teams** and **Zoom**.
Fetches or reads a transcript, sends it to your chosen AI provider, and produces:

- Executive summary
- Key discussion points
- Decisions made
- Action items (owner · priority · deadline)
- To-do list
- Open questions

Output is printed in the terminal and saved as `.json` + `.md` files.

---

## Supported AI Providers

| Provider | Flag | Default model | Key needed |
|---|---|---|---|
| **Claude** (Anthropic) | `--provider claude` | `claude-opus-4-8` | `ANTHROPIC_API_KEY` |
| **OpenAI** | `--provider openai` | `gpt-4o` | `OPENAI_API_KEY` |
| **Gemini** (Google) | `--provider gemini` | `gemini-2.0-flash` | `GOOGLE_API_KEY` |
| **OpenRouter** | `--provider openrouter` | `anthropic/claude-opus-4-8` | `OPENROUTER_API_KEY` |
| **Ollama** (local) | `--provider ollama` | `llama3.2` | none — runs locally |

You only need the key for the provider you choose. Ollama needs no key — just a running local server.

---

## Prerequisites

- Python 3.11+
- At least one AI provider configured (see Step 4)
- For MS Teams: an Azure App Registration
- For Zoom: a Server-to-Server OAuth app
- For Ollama: [Ollama](https://ollama.com) installed and running

---

## Step-by-Step Setup

### Step 1 — Clone the project

```bash
git clone <your-repo-url>
cd meating-agent-by-claude
```

---

### Step 2 — Create a virtual environment

```bash
# Windows
python -m venv .venv
.venv\Scripts\activate

# macOS / Linux
python -m venv .venv
source .venv/bin/activate
```

---

### Step 3 — Install dependencies

```bash
pip install -r requirements.txt
```

Or install as an editable package (registers the `meeting-agent` CLI command):

```bash
pip install -e .
```

---

### Step 4 — Configure credentials

Copy the template and fill in what you need:

```bash
cp .env.example .env
```

Open `.env` — set only the keys for the providers and platforms you use:

```env
# AI providers — set at least one
ANTHROPIC_API_KEY=sk-ant-...
OPENAI_API_KEY=sk-...
GOOGLE_API_KEY=AIza...
OPENROUTER_API_KEY=sk-or-...

# Ollama: no key needed — set base URL only if not using localhost
# OLLAMA_BASE_URL=http://localhost:11434/v1

# MS Teams (Azure App Registration)
AZURE_TENANT_ID=xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx
AZURE_CLIENT_ID=xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx
AZURE_CLIENT_SECRET=your-client-secret

# Zoom (Server-to-Server OAuth App)
ZOOM_ACCOUNT_ID=xxxxxxxxxxxxxxxx
ZOOM_CLIENT_ID=xxxxxxxxxxxxxxxx
ZOOM_CLIENT_SECRET=xxxxxxxxxxxxxxxx

# Output directory (default: ./output)
OUTPUT_DIR=./output
```

#### 4a. MS Teams Setup

1. Go to [Azure Portal → App Registrations](https://portal.azure.com/#blade/Microsoft_AAD_IAM/ActiveDirectoryMenuBlade/RegisteredApps)
2. Click **New registration** → name it → Register
3. Note the **Application (client) ID** → `AZURE_CLIENT_ID`
4. Note the **Directory (tenant) ID** → `AZURE_TENANT_ID`
5. Go to **Certificates & secrets** → **New client secret** → copy the value → `AZURE_CLIENT_SECRET`
6. Go to **API permissions** → **Add a permission** → **Microsoft Graph** → **Application permissions**
7. Add these permissions, then click **Grant admin consent**:
   - `OnlineMeetings.Read.All`
   - `OnlineMeetingTranscript.Read.All`

> **Note:** Transcripts are only available after a meeting ends and Teams processes the recording. The organizer must have transcription enabled.

#### 4b. Zoom Setup

1. Go to [Zoom Marketplace → Develop → Build App](https://marketplace.zoom.us/develop/create)
2. Choose **Server-to-Server OAuth** → Create
3. Note the **Account ID**, **Client ID**, **Client Secret**
4. Under **Scopes**, add: `meeting:read:admin` and `recording:read:admin`
5. Activate the app

> **Note:** The host must have **Cloud Recording** and **Audio Transcript** enabled in their Zoom settings.

#### 4c. Ollama Setup (local models)

```bash
# Install Ollama: https://ollama.com
# Then pull a model:
ollama pull llama3.2        # default
ollama pull qwen2.5:7b      # good quality / small size
ollama pull qwen2.5:14b     # better JSON schema adherence
ollama pull mistral
```

Ollama runs at `http://localhost:11434` by default. Set `OLLAMA_BASE_URL` in `.env` only if using a remote Ollama host.

---

### Step 5 — Run the agent

#### Check which providers are configured

```bash
meeting-agent providers
```

#### Option A — Analyze a local transcript file

```bash
# Default provider (Claude)
meeting-agent local transcript.vtt

# Switch provider
meeting-agent local transcript.vtt --provider openai
meeting-agent local transcript.vtt --provider gemini
meeting-agent local transcript.vtt --provider ollama

# Override model
meeting-agent local transcript.vtt --provider openai --model gpt-4o-mini
meeting-agent local transcript.vtt --provider ollama --model qwen2.5:14b
meeting-agent local transcript.vtt --provider openrouter --model meta-llama/llama-3.1-70b-instruct

# With metadata
meeting-agent local transcript.vtt \
  --meeting-id "q4-planning" \
  --title "Q4 Planning Meeting" \
  --provider claude
```

Accepts **VTT files** (from Teams/Zoom exports) or **plain text** (copy-pasted transcript).

#### Option B — Fetch from MS Teams

```bash
meeting-agent teams <user-id> <meeting-id>
meeting-agent teams alice@company.com MSp1YTA... --provider openai
```

- `<user-id>` — Azure AD user ID or UPN (email) of the organizer
- `<meeting-id>` — Teams online meeting ID

#### Option C — Fetch from Zoom

```bash
meeting-agent zoom <meeting-id>
meeting-agent zoom 123456789 --provider gemini
```

- `<meeting-id>` — numeric Zoom meeting ID from the meeting invite

---

### Step 6 — View the output

```
 Meeting Summary (claude/claude-opus-4-8)
 The Q4 planning meeting covered roadmap priorities and assigned
 ownership for the mobile app launch and API documentation.

Key Points
  - Mobile app launch scheduled for March
  - API documentation deadline moved to next Friday

Decisions
  [green]+ Go with plan B for the authentication module[/green]

Action Items
 Action                        Owner   Priority  Deadline
 Send final API spec to Carol  David   HIGH      Wednesday
 Fix session expiry edge cases Bob     HIGH      Thursday

To-Do List
  [ ] [HIGH] Review security checklist (Alice) — due Friday
```

Reports saved to `./output/`:
- `<meeting-id>_<timestamp>.json` — full structured data
- `<meeting-id>_<timestamp>.md` — human-readable markdown

To skip saving: `--no-save`

---

### Step 7 — Run tests

```bash
# Unit tests — no API key or Ollama needed
pytest tests/ -v -k "not integration"

# Integration tests — run only for providers you have configured
pytest tests/ -v -k "claude"       # needs ANTHROPIC_API_KEY
pytest tests/ -v -k "openai"       # needs OPENAI_API_KEY
pytest tests/ -v -k "gemini"       # needs GOOGLE_API_KEY
pytest tests/ -v -k "openrouter"   # needs OPENROUTER_API_KEY
pytest tests/ -v -k "ollama"       # needs Ollama running locally
```

---

## All CLI Options

```
meeting-agent providers
  Show all providers and whether they are configured.

meeting-agent local [OPTIONS] TRANSCRIPT
  --provider  -p TEXT   claude | openai | gemini | openrouter | ollama [default: claude]
  --model     -m TEXT   Override the default model for the chosen provider
  --meeting-id   TEXT   Meeting identifier [default: local-meeting]
  --title        TEXT   Meeting title [default: Meeting]
  --platform     TEXT   teams | zoom [default: teams]
  --output-dir   PATH   Directory to save reports
  --no-save             Skip saving reports to disk
  -v, --verbose         Show token counts and raw response preview

meeting-agent teams [OPTIONS] USER_ID MEETING_ID
  --provider -p / --model -m / --output-dir / --no-save / -v

meeting-agent zoom [OPTIONS] MEETING_ID
  --provider -p / --model -m / --output-dir / --no-save / -v
```

---

## How It Works

```
Transcript (VTT / plain text)
        |
        v
  Platform Client              MS Teams Graph API
  (ms_teams.py /    <--------- or Zoom API v2
   zoom.py)
        |
        v
  TranscriptAnalyzer
  (analyzer.py)
        |
        v
  AI Provider (selected by --provider)
  +-----------+--------+-----------+------------+------------------+
  | Claude    | OpenAI | Gemini    | OpenRouter | Ollama (local)   |
  | opus-4-8  | gpt-4o | 2.0-flash | any model  | llama/qwen/...   |
  | + caching |        |           |            | no API key       |
  +-----------+--------+-----------+------------+------------------+
        |
        v
  MeetingAnalysis (Pydantic)
   +-- MeetingNotes   (summary, key points, decisions, questions)
   +-- ActionItem[]   (action, owner, priority, deadline)
   +-- TodoItem[]     (task, assignee, due date, priority)
        |
        v
  Terminal (rich) + output/*.md + output/*.json
```

**Prompt caching (Claude only)** — the system prompt is cached server-side with `cache_control: ephemeral`. Repeated analyses cost ~90% less on the system prompt tokens.

**Structured output** — Claude uses a native JSON schema enforced by the API. Other providers receive the schema description in the system prompt and use JSON mode. `parse_analysis` auto-unwraps responses from models that add an extra nesting layer.

---

## Project Structure

```
meating-agent-by-claude/
├── meeting_agent/
│   ├── providers/
│   │   ├── base.py              # AIProvider ABC, shared prompts/schema, factory
│   │   ├── anthropic_provider.py
│   │   ├── openai_provider.py
│   │   ├── gemini_provider.py
│   │   ├── openrouter_provider.py
│   │   └── ollama_provider.py   # local models via Ollama
│   ├── agent/
│   │   ├── analyzer.py          # thin coordinator — selects provider
│   │   └── meeting_agent.py     # orchestrates fetch -> analyze -> save
│   ├── integrations/
│   │   ├── ms_teams.py          # Microsoft Graph API + VTT parser
│   │   └── zoom.py              # Zoom API v2 + VTT parser
│   ├── models/
│   │   ├── meeting.py           # Meeting, Transcript, TranscriptSegment
│   │   └── output.py            # MeetingAnalysis, ActionItem, TodoItem
│   ├── utils/config.py          # Pydantic settings from .env
│   └── main.py                  # Typer CLI
├── tests/
│   └── test_analyzer.py         # 11 unit tests + 5 integration tests
├── transcripts/                 # sample VTT files
├── .env.example
├── .gitignore
├── pyproject.toml
└── requirements.txt
```
