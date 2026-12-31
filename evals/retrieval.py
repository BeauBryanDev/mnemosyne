"""Measures whether search finds the right note or memory. It calls no LLM.

Run it from the repository root: python -m evals.retrieval

The questions are personal, so they live outside the repository. Each one has a
language and what should be found:

- {q: "Where are repair prices stored?", lang: en, note: COLCAR}
- {q: "Donde cene el 20 de diciembre?", lang: es, memory: [Barichara]}
- {q: "How is it deployed on Kubernetes?", lang: en, none: true}
"""

import argparse
from collections.abc import Callable
from dataclasses import dataclass
from difflib import get_close_matches
from functools import lru_cache
from pathlib import Path
from statistics import mean

import yaml

from app.application.services.keywords import fold
from app.application.usecases.memory_usecases import MemoryUseCases
from app.application.usecases.note_usecases import NoteUseCases
from app.bootstrap import build_core, build_notes
from app.core.config import get_settings
from app.domain.models.errors import NotesError

TOP = 5
THRESHOLDS = (0.15, 0.25, 0.35, 0.45, 0.55)
CURRENT_THRESHOLD = 0.25
# No similarity can reach it, so only the keyword search is left.
KEYWORDS_ONLY = 2.0


@dataclass(frozen=True)
class Question:
    number: int
    text: str
    lang: str
    kind: str
    expected: tuple[str, ...]


@dataclass(frozen=True)
class Outcome:
    question: Question
    rank: int | None
    found: tuple[str, ...]


class CachedQueries:
    """Every threshold asks the same questions, so each is embedded once."""

    def __init__(self, embeddings) -> None:
        self.model_name = embeddings.model_name
        self.dimensions = embeddings.dimensions
        self.embed_document = embeddings.embed_document
        self.embed_query = lru_cache(maxsize=None)(embeddings.embed_query)


def load_questions(path: Path) -> list[Question]:
    try:
        items = yaml.safe_load(path.read_text("utf-8"))
    except FileNotFoundError:
        raise SystemExit(f"Questions not found: {path}") from None
    except yaml.YAMLError as error:
        raise SystemExit(f"The questions are not valid YAML: {error}") from None
    questions = []
    for number, item in enumerate(items or [], start=1):
        kinds = [kind for kind in ("note", "memory", "none") if kind in item]
        if len(kinds) != 1:
            raise SystemExit(f"Question {number} needs one of: note, memory, none")
        value = item[kinds[0]]
        expected = value if isinstance(value, list) else [value]
        questions.append(
            Question(
                number=number,
                text=item["q"],
                lang=item.get("lang", "?"),
                kind=kinds[0],
                expected=tuple(str(name).strip() for name in expected),
            )
        )
    return questions


def split_ready(
    questions: list[Question], titles: list[str]
) -> tuple[list[Question], list[str]]:
    """Leave out questions whose expected note is missing, and say why."""
    known = {fold(title): title for title in titles}
    ready, problems = [], []
    for question in questions:
        missing = (
            [name for name in question.expected if fold(name) not in known]
            if question.kind == "note"
            else []
        )
        if not missing:
            ready.append(question)
        for name in missing:
            close = get_close_matches(fold(name), known, n=3, cutoff=0.5)
            hint = ", ".join(known[key] for key in close) or "no similar title"
            reason = "has no expected note" if name == "?" else f"no note {name!r}"
            problems.append(
                f"Question {question.number}: {reason}"
                + ("" if name == "?" else f" (similar: {hint})")
            )
    return ready, problems


def find_leaks(questions: list[Question], notes: NoteUseCases) -> set[str]:
    """Notes that contain the questions themselves would make the result false."""
    leaks = set()
    for question in questions:
        start = fold(question.text)[:60]
        for hit in notes.search(question.text, limit=TOP).hits:
            if start in fold(hit.text):
                leaks.add(hit.note.path)
    return leaks


def search_notes(notes: NoteUseCases, question: Question) -> Outcome:
    hits = notes.search(question.text, limit=TOP).hits
    titles = tuple(dict.fromkeys(hit.note.title for hit in hits))
    wanted = {fold(name) for name in question.expected}
    return Outcome(question, _rank(titles, lambda t: fold(t) in wanted), titles)


def search_memories(memories: MemoryUseCases, question: Question) -> Outcome:
    texts = tuple(h.memory.content for h in memories.search(question.text, limit=TOP))
    wanted = [fold(word) for word in question.expected]
    rank = _rank(texts, lambda text: any(word in fold(text) for word in wanted))
    return Outcome(question, rank, texts)


def _rank(results: tuple[str, ...], is_right: Callable[[str], bool]) -> int | None:
    for position, result in enumerate(results, start=1):
        if is_right(result):
            return position
    return None


def metrics(outcomes: list[Outcome]) -> str:
    if not outcomes:
        return "no questions"
    ranks = [outcome.rank for outcome in outcomes]
    first = mean(rank == 1 for rank in ranks)
    top = mean(rank is not None for rank in ranks)
    mrr = mean(1 / rank if rank else 0 for rank in ranks)
    return (
        f"first {first:4.0%}   top {TOP} {top:4.0%}   MRR {mrr:.2f}"
        f"   (n={len(outcomes)})"
    )


def report_notes(
    questions: list[Question], notes_at: Callable[[float], NoteUseCases]
) -> None:
    current = notes_at(CURRENT_THRESHOLD)
    with_answer = [q for q in questions if q.kind == "note"]
    without_answer = [q for q in questions if q.kind == "none"]
    outcomes = [search_notes(current, question) for question in with_answer]

    print("\nNotes, with the current search")
    print(f"  all            {metrics(outcomes)}")
    for lang in sorted({q.lang for q in with_answer}):
        print(f"  {lang:<14} {metrics([o for o in outcomes if o.question.lang == lang])}")

    print("\nNotes, by similarity threshold")
    print("  'noise' counts questions without an answer that still got results")
    for threshold in (KEYWORDS_ONLY, *THRESHOLDS):
        notes = notes_at(threshold)
        name = "keywords only" if threshold == KEYWORDS_ONLY else f"{threshold:.2f}"
        noisy = sum(bool(search_notes(notes, q).found) for q in without_answer)
        found = metrics([search_notes(notes, q) for q in with_answer])
        print(f"  {name:<14} {found}   noise {noisy}/{len(without_answer)}")

    misses = [outcome for outcome in outcomes if outcome.rank != 1]
    if misses:
        print("\nNot in first place (question, position, notes found)")
    for miss in misses:
        print(f"  {miss.question.number:>3}  {miss.rank or '-'}  {', '.join(miss.found)}")


def report_memories(questions: list[Question], memories: MemoryUseCases) -> None:
    asked = [question for question in questions if question.kind == "memory"]
    if not asked:
        return
    outcomes = [search_memories(memories, question) for question in asked]
    print("\nMemories")
    print(f"  all            {metrics(outcomes)}")
    missed = [str(o.question.number) for o in outcomes if o.rank != 1]
    if missed:
        print(f"  not in first place: question {', '.join(missed)}")


def main() -> None:
    settings = get_settings()
    parser = argparse.ArgumentParser(description="Evaluate search")
    parser.add_argument(
        "questions",
        nargs="?",
        type=Path,
        default=settings.data_dir / "evals" / "questions.yaml",
    )
    questions = load_questions(parser.parse_args().questions)
    core = build_core(settings)
    if core.notes is None:
        raise SystemExit("Set MNEMOSYNE_VAULT_DIR in .env first")

    print("Waiting for the notes index")
    core.notes.start_sync().join()
    status = core.notes.status()
    if status.problem:
        raise SystemExit(status.problem)

    embeddings = CachedQueries(core.embeddings)

    @lru_cache(maxsize=None)
    def notes_at(threshold: float) -> NoteUseCases:
        return build_notes(settings, embeddings, threshold)

    try:
        ready, problems = split_ready(questions, core.notes.titles())
        leaks = find_leaks([q for q in ready if q.kind != "memory"], core.notes)
    except NotesError as error:
        raise SystemExit(str(error)) from None
    if leaks:
        raise SystemExit(
            "These notes contain the questions, so the result would be false. "
            "Move them out of the vault:\n  " + "\n  ".join(sorted(leaks))
        )

    print(f"{status.indexed} notes, {len(ready)} of {len(questions)} questions ready")
    for problem in problems:
        print(f"  {problem}")
    report_notes(ready, notes_at)
    report_memories(ready, core.memories)


if __name__ == "__main__":
    main()
