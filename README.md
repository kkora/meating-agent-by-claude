# Meeting Agent by Claude

Automatically joins MS Teams or Zoom meetings, fetches the transcript, and uses **Claude claude-opus-4-8** to produce:

- Executive summary
- Key discussion points
- Decisions made
- Action items (owner + priority + deadline)
- To-do list
- Open questions

Output is printed in the terminal and saved as `.json` + `.md` files.

---

## Prerequisites

- Python 3.11 or higher
- An [Anthropic API key](https://console.anthropic.com/)
- For MS Teams: an Azure App Registration (see [Step 4a](#4a-ms-teams-setup))
- For Zoom: a Server-to-Server OAuth app (see [Step 4b](#4b-zoom-setup))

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

Or install as an editable package (gives you the `meeting-agent` CLI command):

```bash
pip install -e .
```

---

### Step 4 — Configure credentials

Copy the example env file and fill in your keys:

```bash
cp .env.example .env
```

Open `.env` and set the values you need:

```env
# Required for all usage
ANTHROPIC_API_KEY=sk-ant-...

# Required only for MS Teams
AZURE_TENANT_ID=xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx
AZURE_CLIENT_ID=xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx
AZURE_CLIENT_SECRET=your-client-secret

# Required only for Zoom
ZOOM_ACCOUNT_ID=xxxxxxxxxxxxxxxx
ZOOM_CLIENT_ID=xxxxxxxxxxxxxxxx
ZOOM_CLIENT_SECRET=xxxxxxxxxxxxxxxx

# Optional — where to save reports (default: ./output)
OUTPUT_DIR=./output
```

#### 4a. MS Teams Setup

1. Go to [Azure Portal → App Registrations](https://portal.azure.com/#blade/Microsoft_AAD_IAM/ActiveDirectoryMenuBlade/RegisteredApps)
2. Click **New registration** → name it (e.g. `meeting-agent`) → Register
3. Note the **Application (client) ID** → `AZURE_CLIENT_ID`
4. Note the **Directory (tenant) ID** → `AZURE_TENANT_ID`
5. Go to **Certificates & secrets** → **New client secret** → copy the value → `AZURE_CLIENT_SECRET`
6. Go to **API permissions** → **Add a permission** → **Microsoft Graph** → **Application permissions**
7. Add these permissions, then click **Grant admin consent**:
   - `OnlineMeetings.Read.All`
   - `OnlineMeetingTranscript.Read.All`

> **Note:** Transcripts are only available after a meeting has ended and Teams has processed the recording. The meeting organizer must have transcription enabled.

#### 4b. Zoom Setup

1. Go to [Zoom Marketplace → Develop → Build App](https://marketplace.zoom.us/develop/create)
2. Choose **Server-to-Server OAuth** → Create
3. Note the **Account ID**, **Client ID**, **Client Secret**
4. Under **Scopes**, add:
   - `meeting:read:admin`
   - `recording:read:admin`
5. Activate the app

> **Note:** Zoom transcripts are generated from cloud recordings. The host must have **Cloud Recording** and **Audio Transcript** enabled in their Zoom account settings.

---

### Step 5 — Run the agent

#### Option A — Analyze a local transcript file

Use this to test without any API credentials beyond Anthropic:

```bash
# If installed as package
meeting-agent local path/to/transcript.vtt

# Or run directly
python -m src.main local path/to/transcript.vtt

# With options
meeting-agent local transcript.vtt \
  --meeting-id "q4-planning" \
  --title "Q4 Planning Meeting" \
  --platform teams
```

The agent accepts:
- **VTT files** (standard WebVTT format from Teams/Zoom exports)
- **Plain text files** (e.g. copy-pasted transcript)

#### Option B — Fetch from MS Teams

```bash
meeting-agent teams <user-id> <meeting-id>
```

- `<user-id>` — the Azure AD user ID or UPN (email) of the meeting organizer
- `<meeting-id>` — the Teams online meeting ID (from the Graph API or meeting link)

Example:

```bash
meeting-agent teams alice@company.com MSp1YTAwMDAwMDAtMDAwMC0wMDAwLTAwMDAtMDAwMDAwMDAwMDAwtevent...
```

#### Option C — Fetch from Zoom

```bash
meeting-agent zoom <meeting-id>
```

- `<meeting-id>` — the numeric Zoom meeting ID (visible in the meeting invite)

Example:

```bash
meeting-agent zoom 123456789
```

---

### Step 6 — View the output

The agent prints a formatted report to the terminal:

```
╭─ Meeting Summary ──────────────────────────────────────╮
│ The Q4 planning meeting covered roadmap priorities...  │
╰────────────────────────────────────────────────────────╯

Key Points
  • Mobile app launch scheduled for March
  • API documentation deadline moved to next Friday
  ...

Action Items
┌────────────────────────────────┬───────┬──────────┬──────────┐
│ Action                         │ Owner │ Priority │ Deadline │
├────────────────────────────────┼───────┼──────────┼──────────┤
│ Send final API spec to Carol   │ David │ HIGH     │ Wednesday│
│ Fix session expiry edge cases  │ Bob   │ HIGH     │ Thursday │
└────────────────────────────────┴───────┴──────────┴──────────┘

✓ Report saved to output/my-meeting_20241201_143022.md
```

Reports are saved to `./output/` (configurable via `OUTPUT_DIR`):
- `<meeting-id>_<timestamp>.json` — full structured data
- `<meeting-id>_<timestamp>.md` — human-readable markdown report

To skip saving: `meeting-agent local transcript.vtt --no-save`

---

### Step 7 — Run tests

Unit tests (no API key needed):

```bash
pytest tests/ -v
```

Integration test (hits the Claude API — requires `ANTHROPIC_API_KEY` in `.env`):

```bash
pytest tests/ -v -k integration
```

---

## All CLI Options

```
meeting-agent local [OPTIONS] TRANSCRIPT
  --meeting-id TEXT     Identifier for the meeting [default: local-meeting]
  --title TEXT          Meeting title [default: Meeting]
  --platform TEXT       teams or zoom [default: teams]
  --output-dir PATH     Directory to save reports
  --no-save             Don't save reports to disk
  -v, --verbose         Show token usage and debug info

meeting-agent teams [OPTIONS] USER_ID MEETING_ID
  --output-dir PATH
  --no-save
  -v, --verbose

meeting-agent zoom [OPTIONS] MEETING_ID
  --output-dir PATH
  --no-save
  -v, --verbose
```

---

## How It Works

```
Transcript (VTT / plain text)
        │
        ▼
  Platform Client          MS Teams Graph API
  (ms_teams.py /    ◄──── or Zoom API v2
   zoom.py)
        │
        ▼
  TranscriptAnalyzer  ──►  Claude claude-opus-4-8
  (analyzer.py)             • Adaptive thinking
                            • Prompt caching (system prompt)
                            • Structured output (JSON schema)
        │
        ▼
  MeetingAnalysis (Pydantic)
   ├── MeetingNotes (summary, key points, decisions, questions)
   ├── ActionItem[] (action, owner, priority, deadline)
   └── TodoItem[]  (task, assignee, due date, priority)
        │
        ▼
  Terminal (rich) + output/*.md + output/*.json
```

**Prompt caching** — the Claude system prompt is cached with `cache_control: ephemeral`. On repeated analyses, ~90% of system prompt tokens are served from cache, significantly reducing cost and latency.

---

## Project Structure

```
meating-agent-by-claude/
├── src/
│   ├── agent/
│   │   ├── analyzer.py        # Claude API calls, prompt caching, structured output
│   │   └── meeting_agent.py   # Orchestrates fetch → analyze → save
│   ├── integrations/
│   │   ├── ms_teams.py        # Microsoft Graph API client + VTT parser
│   │   └── zoom.py            # Zoom API v2 client + VTT parser
│   ├── models/
│   │   ├── meeting.py         # Meeting, Transcript, TranscriptSegment
│   │   └── output.py          # MeetingAnalysis, ActionItem, TodoItem, MeetingNotes
│   ├── utils/config.py        # Pydantic settings (reads from .env)
│   └── main.py                # Typer CLI entry point
├── tests/
│   └── test_analyzer.py       # Unit + integration tests
├── .env.example               # Template for credentials
├── .gitignore
├── pyproject.toml
└── requirements.txt
```
