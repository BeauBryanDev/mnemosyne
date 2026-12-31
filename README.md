# Mnemosyne

![Mnemosyne's silver orb listening, with a card asking to confirm the deletion of a memory, on desktop and mobile](frontend/public/mnemosyne_orb_web.png)

Mnemosyne is a voice-first personal memory system: a second brain for one
person. Tell it a thought, an idea, an experience or a fact, and find it later
by meaning or by keyword, in Spanish or English. Memories live in a SQLite
database on your own computer.

You can use it in three ways:

- **Web app**: touch the orb and talk.
- **MCP server**: use your memories from Claude Code or another MCP client.
- **REST API**: for scripts and other local tools.

## Features

- Live voice conversations through the OpenAI Realtime API over WebRTC.
- An orb and ripples that react to your voice and to the agent's.
- Captions of what the agent says. Your own words are not captioned.
- Hybrid search: vector similarity and full-text search, merged into one ranking.
- Filters by type, tag and date. Dates use the day something happened, or the
  day it was saved if that is unknown.
- Deletion by voice that always needs your click: the agent can only show a card.
- Local embeddings by default, or OpenAI embeddings if you prefer.
- Export of every memory as JSON.
- Read-only search over your Obsidian notes, by meaning, folder, tag and link.

## Requirements

- Python 3.13
- Node.js 20.19+ or 22.12+, for the web app
- An OpenAI API key, only for voice or OpenAI embeddings

## Installation

From the repository root:

```bash
python3.13 -m venv dorth
source dorth/bin/activate
pip install -r requirements.txt
cp eg.env .env

cd frontend
npm install
npm run build
cd ..
```

To use voice, set `OPENAI_API_KEY` in `.env`. The local embedding model is
downloaded the first time the server starts, so that start needs an internet
connection and takes longer.

## Run

One command, from the repository root, starts everything:

```bash
source dorth/bin/activate
python -m app.main
```

Open <http://127.0.0.1:8000>, touch the orb and allow the microphone. Touch it
again to end the call. Press `Ctrl+C` in the terminal to stop.

| Address | What it is |
| --- | --- |
| <http://127.0.0.1:8000> | Web app |
| <http://127.0.0.1:8000/docs> | Interactive API documentation |

It is a single process: the backend also serves the compiled web app from
`frontend/dist`. After updating the code, run `npm run build` in `frontend/`
again.

## Configuration

Settings are read from the environment and from `.env`.

| Variable | Default | Purpose |
| --- | --- | --- |
| `OPENAI_API_KEY` | none | Enables voice and OpenAI embeddings |
| `MNEMOSYNE_EMBEDDING_BACKEND` | `local` | `local` (FastEmbed) or `openai` |
| `MNEMOSYNE_DATA_DIR` | `~/.mnemosyne` | Database, embedding model and logs |
| `MNEMOSYNE_VAULT_DIR` | none | Your Obsidian vault, to search your notes |
| `MNEMOSYNE_REALTIME_MODEL` | `gpt-realtime-2.1-mini` | Voice model |
| `MNEMOSYNE_WEB_SEARCH` | `false` | Lets the voice agent search the web, at a cost per search |
| `MNEMOSYNE_WEB_PORT` | `8000` | Backend port |
| `MNEMOSYNE_LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING` or `ERROR` |

- If you change the port and develop the frontend, update the proxy in
  `frontend/vite.config.ts` too.
- A database belongs to the embedding model that created it. To switch the
  backend, use a new data directory; there is no re-embedding tool yet.

## Voice agent

Audio travels directly between the browser and OpenAI. The backend opens the
call, so the API key never reaches the browser, and joins the same call over a
second connection to run the memory tools:

```text
Browser  <------ audio and captions (WebRTC) ------>  OpenAI Realtime
   |                                                        ^
   | POST /api/voice/calls                                  | tool calls
   v                                                        v
Backend  <------------ second connection -------------------+
   |
   v
SQLite (local)
```

| Tool | What it does |
| --- | --- |
| `save_memory` | Stores a memory, only when you explicitly ask |
| `search_memories` | Finds memories by meaning and keywords |
| `list_memories` | Lists memories, for example from a given day |
| `propose_deletion` | Shows a card with the memory; deletes nothing |
| `search_notes` | Finds passages in your notes, if a vault is configured |
| `note_connections` | Lists the notes linked to and from one note |

When you ask to delete a memory, the web app loads it from the database and
shows it in a card. It is deleted only if you press **Delete**; a spoken "yes"
does nothing. Memories cannot be edited by voice yet.

## Obsidian notes

Set your vault in `.env` and restart:

```bash
MNEMOSYNE_VAULT_DIR=~/my-vault
```

Then ask by voice or from Claude Code: "what did I write about RAG?", "search my
notes in Projects", "what is linked to that note?". Answers name their note.

- **Read-only.** Mnemosyne never writes to your vault.
- **Always current.** Each search first looks for added, changed or deleted
  notes, and processes only those.
- **Apart from your memories.** Notes live in their own index, `notes.db`. You
  can delete that file at any time; it is rebuilt from the vault.
- **Uses your structure.** Folders and tags work as filters, including
  subfolders and nested tags, and `[[links]]` are followed in both directions.
- **Skips credentials.** A note that seems to hold a password, token or private
  key is not indexed. `GET /api/notes/status` lists the skipped notes. This is a
  safety net, not a guarantee: keep your secrets in a password manager.

Hidden folders, such as `.obsidian` and `.trash`, and symbolic links are ignored.

## MCP server

The MCP server runs over stdio and uses the same database as the web app. To
add it to Claude Code, run this from the repository root:

```bash
claude mcp add mnemosyne --env PYTHONPATH="$PWD" -- \
  "$PWD/dorth/bin/python" -m app.infrastructure.mcp
```

Tools: `save_memory`, `search_memories`, `list_memories`, `list_tags`,
`get_memory`, `update_memory` and `delete_memory`. With a vault configured, also
`search_notes`, `read_note`, `note_connections` and `notes_status`.

Unlike the voice agent, an MCP client can update and delete memories directly.
The server marks both tools as destructive and instructs the client to ask you
first, but that confirmation depends on the client.

## API

| Method and path | Purpose |
| --- | --- |
| `GET /api/health` | Health check |
| `POST /api/memories` | Create a memory |
| `GET /api/memories` | List memories, newest first, with filters and pagination |
| `POST /api/memories/search` | Search by meaning and keywords |
| `GET /api/memories/{id}` | Read a memory |
| `PATCH /api/memories/{id}` | Update a memory |
| `DELETE /api/memories/{id}` | Permanently delete a memory |
| `GET /api/tags` | List tags with their counts |
| `GET /api/export` | Download every memory as JSON |
| `POST /api/notes/search` | Search your notes |
| `GET /api/notes/status` | Indexed and skipped notes |
| `POST /api/voice/calls` | Start a voice call |

A memory has a `memory_type`: `thought`, `idea`, `experience` or `fact`.

```bash
curl -X POST http://127.0.0.1:8000/api/memories \
  -H 'Content-Type: application/json' \
  -d '{"content": "Dinner in Barichara", "memory_type": "experience",
       "tags": ["family"], "occurred_at": "2026-12-20"}'
```

## Privacy

What stays on your computer:

- The database, the logs and, by default, the embedding model.
- Logs record memory ids and counts, never the content.
- Captions are kept in the browser's memory only, never saved.

What leaves it:

- **During a voice call**, OpenAI receives your voice, the memories the agent
  saves or finds, and the passages it finds in your notes.
- **With `MNEMOSYNE_WEB_SEARCH=true`**, OpenAI also receives the web queries the
  agent writes. It is told to leave out private details, but that is not a
  guarantee, and the web app does not show the queries yet.
- **With `MNEMOSYNE_EMBEDDING_BACKEND=openai`**, OpenAI receives the text of
  every memory you save, every note in your vault and every search.
- **Through MCP**, the client you connect receives the memories and notes it reads,
  and may send them to its own model provider.

Other things to know:

- There is no login. The backend listens only on `127.0.0.1` and rejects
  requests for other host names. Do not expose it to a network.
- The database and exports are not encrypted.
- Deleting a memory also removes it from the search index and the write-ahead
  log. It does not touch your exports, or the `memories.v1-backup.db` file
  created when an old database is upgraded.

## Architecture

The backend uses ports and adapters, with dependencies pointing toward the
domain:

```text
app/
  domain/            models, errors and interfaces (ports)
  application/
    usecases/        save, search, list, update, delete, export
    services/        keyword extraction and rank fusion
    agent/           voice agent prompt and tools
  infrastructure/
    database/        SQLite repository, schema and migrations
    embeddings/      local FastEmbed adapter
    obsidian/        read-only vault reader
    openai/          OpenAI embeddings and Realtime voice
    mcp/             MCP server
  api/               FastAPI routes
  core/              settings and logging
  bootstrap.py       builds and connects the parts
  main.py            FastAPI application
frontend/src/
  components/        orb, ripples, captions and deletion card
  hooks/             voice call and pending deletions
  services/          voice connection and memory requests
tests/               backend tests
```

**Backend:** Python, FastAPI, Pydantic, SQLite with sqlite-vec and FTS5,
FastEmbed, OpenAI and MCP.
**Frontend:** React, TypeScript, Vite, Tailwind CSS 3 and orb-ui.

### How search works

1. The query is embedded and compared with every memory by cosine similarity.
   Weak matches are dropped.
2. Its keywords, without Spanish and English stopwords, go through full-text
   search, ignoring accents.
3. Both rankings are merged with reciprocal rank fusion. If neither finds
   anything, the result is empty instead of a bad guess.

## Development

To see frontend changes as you save them, keep the backend running and start
the Vite development server in a second terminal. It opens on
<http://localhost:5173> and forwards `/api` to port 8000.

```bash
cd frontend
npm run dev
```

Checks:

```bash
# Backend tests, from the repository root
pytest

# Frontend type check, build and lint
cd frontend
npm run build
npm run lint
```

The backend tests use a temporary database and fake embeddings, so they need no
API key, network or model download. There are no frontend tests yet.

## License

[GNU General Public License v3.0](LICENSE)
