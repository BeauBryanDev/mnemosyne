import json
import os

import pytest
from fastapi.testclient import TestClient
from mcp.client import Client

from app.application.agent.memory_agent import MemoryAgent
from app.application.services.credentials import has_credential
from app.application.usecases.memory_usecases import MemoryUseCases
from app.application.usecases.note_usecases import NoteUseCases
from app.domain.models.errors import NotesError
from app.infrastructure.database.sqlite_note_index import SqliteNoteIndex
from app.infrastructure.mcp.server import create_server
from app.infrastructure.obsidian.vault import ObsidianVault, parse_note
from app.main import create_app


class CountingEmbeddings:
    """Similar only when the text shares the word 'cyber'."""

    def __init__(self):
        self.documents = 0

    def embed_document(self, text):
        self.documents += 1
        return self.embed_query(text)

    def embed_query(self, text):
        return [1.0, 0.0] if "cyber" in text.lower() else [0.0, 1.0]


@pytest.fixture
def vault(tmp_path):
    root = tmp_path / "vault"
    write(root, "Projects/Agithar.md", "A cyber agent. See [[RAG notes|my notes]].")
    write(root, "Projects/Old/River.md", "Archived. #project/vision")
    write(root, "RAG notes.md", "---\ntags: [rag, study]\n---\n# Ranking\nUses MRR.")
    write(root, ".trash/Deleted.md", "cyber secret plan")
    write(root, ".obsidian/workspace.md", "cyber")
    return root


@pytest.fixture
def embeddings():
    return CountingEmbeddings()


@pytest.fixture
def notes(tmp_path, vault, embeddings):
    index = SqliteNoteIndex(tmp_path / "notes.db", "vault:fake:2")
    return NoteUseCases(ObsidianVault(vault), index, embeddings, patience=30)


def write(root, path, text):
    file = root / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text, encoding="utf-8")
    return file


def titles(found):
    return [hit.note.title for hit in found.hits]


def test_search_cites_the_note_and_its_links(notes):
    found = notes.search("cyber")
    assert titles(found) == ["Agithar"]
    assert found.hits[0].note.path == "Projects/Agithar.md"
    assert found.hits[0].linked_notes == ("RAG notes",)
    assert not found.still_indexing


def test_only_changed_notes_are_processed(notes, vault, embeddings):
    assert notes.status().indexed == 3
    first = embeddings.documents
    notes.status()
    assert embeddings.documents == first

    write(vault, "RAG notes.md", "Now about cyber ranking, with a new length.")
    assert set(titles(notes.search("cyber"))) == {"Agithar", "RAG notes"}
    assert embeddings.documents == first + 1

    (vault / "Projects/Agithar.md").unlink()
    write(vault, "New.md", "Fresh cyber note")
    assert set(titles(notes.search("cyber"))) == {"RAG notes", "New"}


def test_folder_and_tag_filters(notes):
    assert titles(notes.search("archived", folder="projects")) == ["River"]
    assert titles(notes.search("archived", folder="OLD")) == ["River"]
    assert titles(notes.search("archived", tag="#project")) == ["River"]
    assert titles(notes.search("MRR", tag="rag")) == ["RAG notes"]
    with pytest.raises(NotesError, match="project/vision"):
        notes.search("archived", tag="unknown")


def test_connections_go_both_ways(notes):
    found = notes.connections("rag NOTES")
    assert [note.title for note in found.linked_from] == ["Agithar"]
    assert found.links_to == []
    with pytest.raises(NotesError):
        notes.connections("Nothing")


def test_notes_with_credentials_are_never_indexed(notes, vault, tmp_path):
    secret = "Hunter2!forever"
    notes.status()
    write(vault, "RAG notes.md", f"cyber server\npassword: {secret}")
    status = notes.status()

    assert [(note.path, note.reason) for note in status.skipped] == [
        ("RAG notes.md", "may contain a credential")
    ]
    assert titles(notes.search("cyber server")) == ["Agithar"]
    with pytest.raises(NotesError):
        notes.read("RAG notes")
    stored = b"".join(file.read_bytes() for file in tmp_path.glob("notes.db*"))
    assert secret.encode() not in stored
    assert b"Uses MRR" not in stored


@pytest.mark.parametrize(
    "text",
    [
        "Contraseña: Barichara2026",
        "**password**: `p4ssword!`",
        "OPENAI_API_KEY=sk-proj-abcdefghijklmnop1234",
        "postgres://admin:hunter22@db.local/app",
        "-----BEGIN OPENSSH PRIVATE KEY-----",
        "github token ghp_" + "a1" * 18,
    ],
)
def test_detects_credentials(text):
    assert has_credential(text)


@pytest.mark.parametrize(
    "text",
    [
        "Tokens are pieces of text; max_tokens: 4096 is the limit",
        "password: your_password_1",
        "api_key = os.environ['OPENAI_API_KEY']",
        "secret: SecretStr | None",
        "postgres://user:<password>@host/db",
        "la clave: entender el problema",
    ],
)
def test_ordinary_text_is_not_a_credential(text):
    assert not has_credential(text)


def test_parser_ignores_code_and_reads_obsidian_syntax():
    note = parse_note(
        "Área/Nota.md",
        "---\ntags: uno, Dos\nup: '[[Índice]]'\n---\n"
        "Intro #tres/cuatro and #2026\n\n## Título\n"
        "[[Otra#Parte|alias]] ![[Folder/Third]] [x](Mi%20nota.md) [w](https://a.b/c.md)\n"
        "```python\n# not a heading #notatag [[notalink]]\n```\n",
    )
    assert note.info.folder == "Área"
    assert note.info.tags == ("dos", "tres/cuatro", "uno")
    assert set(note.links) == {"índice", "otra", "folder/third", "mi nota"}
    assert [section.heading for section in note.sections] == ["", "Título"]


def test_long_notes_are_split_without_losing_text():
    words = [f"word{number}" for number in range(500)]
    note = parse_note("Long.md", " ".join(words))
    assert all(len(section.text) <= 500 for section in note.sections)
    assert " ".join(section.text for section in note.sections).split() == words


def test_the_vault_is_never_modified(notes, vault):
    before = {file: file.stat().st_mtime_ns for file in vault.rglob("*")}
    notes.search("cyber")
    notes.connections("Agithar")
    notes.read("Agithar")
    assert {file: file.stat().st_mtime_ns for file in vault.rglob("*")} == before


def test_links_to_files_outside_the_vault_are_ignored(notes, vault, tmp_path):
    outside = write(tmp_path, "outside.md", "cyber outside")
    os.symlink(outside, vault / "Shortcut.md")
    assert titles(notes.search("cyber")) == ["Agithar"]


def test_a_missing_vault_keeps_the_index(notes, vault):
    assert notes.status().indexed == 3
    vault.rename(vault.with_name("moved"))
    with pytest.raises(NotesError, match="not found"):
        notes.search("cyber")
    status = notes.status()
    assert status.indexed == 3
    assert "not found" in status.problem


def test_voice_agent_uses_notes_only_when_configured(notes):
    names = {tool["name"] for tool in MemoryAgent(None).tool_definitions()}
    assert "search_notes" not in names

    agent = MemoryAgent(None, notes)
    found = json.loads(agent.run_tool("search_notes", '{"query": "cyber", "tag": ""}'))
    assert found["notes"][0]["title"] == "Agithar"
    linked = json.loads(agent.run_tool("note_connections", '{"title": "Agithar"}'))
    assert linked["links_to"] == ["RAG notes"]
    unknown = json.loads(
        agent.run_tool("search_notes", '{"query": "cyber", "folder": "Nope"}')
    )
    assert "Projects" in unknown["error"]
    assert "Obsidian" in agent.instructions()


def test_api_searches_notes(notes):
    app = create_app(MemoryUseCases(None, None), note_use_cases=notes)
    with TestClient(app, base_url="http://127.0.0.1:8000") as client:
        found = client.post("/api/notes/search", json={"query": "cyber"}).json()
        assert found["hits"][0]["note"]["title"] == "Agithar"
        assert client.get("/api/notes/status").json()["indexed"] == 3

    with TestClient(
        create_app(MemoryUseCases(None, None)), base_url="http://127.0.0.1:8000"
    ) as client:
        response = client.get("/api/notes/status")
        assert "MNEMOSYNE_VAULT_DIR" in response.json()["detail"]


@pytest.mark.asyncio
async def test_mcp_exposes_the_same_search(notes):
    async with Client(create_server(MemoryUseCases(None, None), notes)) as client:
        tools = {tool.name: tool for tool in (await client.list_tools()).tools}
        assert tools["read_note"].annotations.read_only_hint is True
        found = await client.call_tool("search_notes", {"query": "cyber"})
        whole = await client.call_tool("read_note", {"title": "Agithar"})
        missing = await client.call_tool("read_note", {"title": "../../etc/passwd"})

    assert found.structured_content["hits"][0]["note"]["title"] == "Agithar"
    assert "See [[RAG notes" in whole.structured_content["text"]
    assert missing.is_error
