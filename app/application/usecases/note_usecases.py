import threading

from loguru import logger

from app.application.services.credentials import has_credential
from app.application.services.keywords import extract_keywords, fold
from app.application.services.rank_fusion import fused_scores
from app.domain.models.errors import NotesError
from app.domain.models.note import (
    Connections,
    FileStamp,
    Note,
    NoteHit,
    NoteInfo,
    NoteSearch,
    NoteStatus,
    SectionHit,
    SkipReason,
)
from app.domain.ports.embedding_provider import EmbeddingProvider
from app.domain.ports.note_index import NoteIndex
from app.domain.ports.note_vault import NoteVault

MAX_NOTE_LIMIT = 20
MAX_NOTE_BYTES = 1_000_000
MAX_SECTIONS_PER_NOTE = 2
MAX_SUGGESTIONS = 30


class NoteUseCases:
    """Searches the user's notes. The vault is only read, and the index is a copy
    that can always be rebuilt from it."""

    def __init__(
        self,
        vault: NoteVault,
        index: NoteIndex,
        embeddings: EmbeddingProvider,
        min_similarity: float = 0.25,
        patience: float = 3.0,
    ) -> None:
        self._vault = vault
        self._index = index
        self._embeddings = embeddings
        self._min_similarity = min_similarity
        self._patience = patience
        self._starting = threading.Lock()
        self._worker: threading.Thread | None = None # lock to ensure only one sync thread runs at a time
        self._problem: str | None = None


    def start_sync(self) -> threading.Thread:
        """Bring the index up to date in the background, one run at a time."""
        with self._starting:
            if self._worker is None or not self._worker.is_alive():
                self._worker = threading.Thread(target=self._sync, daemon=True)
                self._worker.start()
                
            return self._worker


    def status(self) -> NoteStatus:
        
        indexing = self._refresh()
        
        return NoteStatus(
            indexed=len(self._index.list_notes()),
            skipped=self._index.list_skipped(),
            indexing=indexing,
            problem=self._problem,
        )

    def titles(self) -> list[str]:
        self._refresh_or_fail()
        return [note.title for note in self._index.list_notes()]

    def search(
        self,
        query: str,
        folder: str | None = None,
        tag: str | None = None,
        limit: int = 5,
    ) -> NoteSearch:
        still_indexing = self._refresh_or_fail()
        paths = self._matching_paths(folder, tag)
        
        if not query.strip() or not paths:
            return NoteSearch([], still_indexing)
        
        limit = max(1, min(limit, MAX_NOTE_LIMIT))
        candidates = limit * 6

        by_meaning = [
            hit
            for hit in self._index.search_by_vector( # search_by_vector packs that list into float32 bytes with sqlite_vec.serialize_float32 , same format used to store the embeddings in the database sqlite vec extension, and then computes the cosine similarity between the query embedding and the stored embeddings in SQL with vec_distance_cosine
                self._embeddings.embed_query(query), # embed_query(query) turns the text into a list[float]
                paths, # list of paths to search in
                candidates # limit of results to return
            )
            if hit.score >= self._min_similarity
        ]
        keywords = extract_keywords(query)
        by_words = (
            self._index.search_by_text(keywords, paths, candidates) if keywords else []
        )
        best = self._best_sections([by_meaning, by_words], limit)
        logger.info("note search results={}", len(best))
        hits = [
            NoteHit(
                note=hit.note,
                heading=hit.heading,
                text=hit.text,
                linked_notes=tuple(
                    note.title for note in self._index.links_from(hit.note.path)
                ),
            )
            for hit in best
        ]
        return NoteSearch(hits, still_indexing)


    def connections(self, title: str) -> Connections:
        self._refresh_or_fail()
        note = self._find(title)
        return Connections(
            note=note,
            links_to=self._index.links_from(note.path),
            linked_from=self._index.links_to(note.path),
        )


    def read(self, title: str) -> Note:
        self._refresh_or_fail()
        note = self._load(self._find(title).path)
        # The file may have changed since it was indexed.
        if has_credential(note.raw):
            raise NotesError("That note may contain a credential, so it is not shared")
        return note


    def _refresh(self) -> bool:
        """Wait briefly for a sync; True means it is still running."""
        worker = self.start_sync()
        worker.join(self._patience)
        return worker.is_alive()


    def _refresh_or_fail(self) -> bool:
        still_indexing = self._refresh()
        if self._problem and not still_indexing:
            raise NotesError(self._problem)
        return still_indexing


    def _sync(self) -> None:
        try:
            changed = self._sync_changes()
        except NotesError as error:
            self._problem = str(error)
            logger.warning("notes sync stopped: notes folder not available")
        except Exception as error:
            self._problem = "The notes could not be indexed; check the server log"
            logger.error("notes sync failed error={}", type(error).__name__)
        else:
            self._problem = None
            if changed:
                logger.info("notes synced changed={}", changed)


    def _sync_changes(self) -> int:
        current = self._vault.scan()
        known = self._index.stamps()
        removed = known.keys() - current.keys()
        
        for path in removed:
            self._index.remove(path)
            
        changed = [path for path in sorted(current) if known.get(path) != current[path]]
        for path in changed:
            self._index_note(path, current[path])
            
        return len(removed) + len(changed)


    def _index_note(self, path: str, stamp: FileStamp) -> None:
        if stamp.size > MAX_NOTE_BYTES:
            self._index.skip(path, stamp, SkipReason.TOO_LARGE)
            return
        try:
            note = self._vault.read(path)
        except (OSError, ValueError):
            self._index.skip(path, stamp, SkipReason.UNREADABLE)
            return
        if has_credential(note.raw):
            self._index.skip(path, stamp, SkipReason.CREDENTIAL)
            return
        embeddings = [
            self._embeddings.embed_document(
                "\n".join(filter(None, [note.info.title, section.heading, section.text]))
            )
            for section in note.sections
        ]
        self._index.put(note, stamp, embeddings)


    def _load(self, path: str) -> Note:
        try:
            return self._vault.read(path)
        except (OSError, ValueError):
            raise NotesError("That note could not be read") from None


    def _matching_paths(self, folder: str | None, 
                        tag: str | None
                        ) -> list[str]:
        
        notes = self._index.list_notes()
        
        if folder and folder.strip("/ "):
            notes = self._in_folder(notes, folder.strip("/ "))
        if tag and tag.strip("# "):
            notes = self._with_tag(notes, tag.strip("# "))
            
        return [note.path for note in notes]


    @staticmethod
    def _in_folder(notes: list[NoteInfo], 
                   folder: str
                   ) -> list[NoteInfo]:
        
        wanted = f"/{fold(folder)}/"
        found = [note for note in notes if wanted in f"/{fold(note.folder)}/"]
        
        if not found:
            options = sorted({note.folder for note in notes if note.folder})
            raise NotesError(_no_match("folder", folder, options))
        
        return found

    @staticmethod
    def _with_tag(notes: list[NoteInfo], tag: str) -> list[NoteInfo]:
        wanted = f"{fold(tag)}/"
        found = [
            note
            for note in notes
            if any(f"{fold(own)}/".startswith(wanted) for own in note.tags)
        ]
        if not found:
            options = sorted({own for note in notes for own in note.tags})
            raise NotesError(_no_match("tag", tag, options))
        
        return found

    def _find(self, title: str) -> NoteInfo:
        notes = self._index.list_notes()
        wanted = fold(title.strip().removesuffix(".md"))
        exact = [
            note
            for note in notes
            if wanted in (fold(note.title), fold(note.path.removesuffix(".md")))
        ]
        found = exact or [note for note in notes if wanted and wanted in fold(note.title)]
        if len(found) == 1:
            return found[0]
        
        if not found:
            raise NotesError(f"There is no note called {title!r}")
        
        options = ", ".join(note.path for note in found[:MAX_SUGGESTIONS])
        
        raise NotesError(f"Several notes match {title!r}: {options}")


    @staticmethod
    def _best_sections(rankings: list[list[SectionHit]], 
                       limit: int
                       ) -> list[SectionHit]:
        
        hits = {hit.section_id: hit for ranking in rankings for hit in ranking}
        scores = fused_scores([[hit.section_id for hit in r] for r in rankings])
        best: list[SectionHit] = []
        per_note: dict[str, int] = {}
        
        for section_id in sorted(scores, key=lambda key: (-scores[key], key)):
            hit = hits[section_id]
            used = per_note.get(hit.note.path, 0)
            
            if used < MAX_SECTIONS_PER_NOTE:
                per_note[hit.note.path] = used + 1
                best.append(hit)
                
        return best[:limit]


def _no_match(kind: str, value: str, options: list[str]) -> str:
    
    listed = ", ".join(options[:MAX_SUGGESTIONS]) or "none"
    
    return f"No notes with {kind} {value!r}. Available: {listed}"
