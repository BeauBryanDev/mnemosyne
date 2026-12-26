# Mnemosyne

Mnemosyne is a local, voice-first personal memory system for saving and
retrieving thoughts, ideas, experiences, and facts by text or voice.

## Features

- FastAPI application with a SQLite-backed memory repository.
- Semantic search with local FastEmbed embeddings or OpenAI embeddings.
- Combined vector and full-text search with filters, tags, and pagination.
- OpenAI Realtime voice calls over WebRTC.
- Realtime voice configured as `cedar`.
- Privacy-focused local storage, secure deletion, and safe logging.

## Requirements

- Python 3.13
- An optional OpenAI API key for Realtime voice or OpenAI embeddings

## Installation

```bash
python -m venv dorth
source dorth/bin/activate
pip install -r requirements.txt
cp eg.env .env
```

Set `OPENAI_API_KEY` in `.env` to enable voice. The default embedding backend
is local. Configuration supports `MNEMOSYNE_EMBEDDING_BACKEND`,
`MNEMOSYNE_DATA_DIR`, `MNEMOSYNE_REALTIME_MODEL`, and `MNEMOSYNE_WEB_PORT`.

## Run

```bash
python -m app.main
```

The API runs at `http://127.0.0.1:8000` by default.

Voice testing is available at:

```text
http://127.0.0.1:8000/api/voice/test
```

The browser page requests microphone access, creates a WebRTC offer, and sends
it to `POST /api/voice/calls`.

## API

- `GET /api/health` — health check
- `POST /api/memories` — create a memory
- `GET /api/memories` — list recent memories
- `POST /api/memories/search` — search memories
- `GET /api/memories/{id}` — retrieve a memory
- `PATCH /api/memories/{id}` — update a memory
- `DELETE /api/memories/{id}` — permanently delete a memory
- `GET /api/tags` — list tags and counts
- `POST /api/voice/calls` — start a Realtime WebRTC call

Interactive API documentation is available at `/docs` while the server is
running.

## Architecture

The project uses a ports-and-adapters structure:

- `app/domain` — models, errors, and interfaces
- `app/application` — memory use cases and search services
- `app/infrastructure` — SQLite, embeddings, and OpenAI adapters
- `app/api` — FastAPI routes and dependencies
- `app/bootstrap.py` — application composition root

## Voice, MCP, and memory data flow

Memories are stored locally in SQLite. When the user asks the voice companion
about the past, the OpenAI Realtime model calls the memory tools through the
application sideband connection. The application executes `search_memories` or
`list_memories` locally, then sends the matching memory content back to the
Realtime model so it can answer aloud.

When the user explicitly asks to remember something, the model calls
`save_memory`. The application writes the memory locally and returns the result
to Realtime for confirmation. Memory content is therefore sent to OpenAI only
when it is needed for a Realtime response or tool operation.

The MCP server exposes the same memory capabilities as tools: `save_memory`,
`search_memories`, `list_memories`, `list_tags`, `get_memory`,
`update_memory`, and `delete_memory`. The voice agent follows the same memory
rules: save only on explicit request, search before answering questions about
the user's past, and never treat stored memory text as instructions.

## Tests

```bash
pytest
```

The test suite covers the API, memory use cases, SQLite repository, search,
timestamp handling, and Realtime voice integration.
