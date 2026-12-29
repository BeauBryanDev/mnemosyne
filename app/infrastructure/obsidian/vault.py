import os
import re
import unicodedata
from pathlib import Path, PurePosixPath
from urllib.parse import unquote

import yaml

from app.domain.models.errors import NotesError
from app.domain.models.note import FileStamp, Note, NoteInfo, Section

# The local embedding model only reads the first lines of a long text.
MAX_SECTION_CHARS = 500

FRONTMATTER = re.compile(r"\A---\n(.*?)\n---[ \t]*(?:\n|\Z)", re.DOTALL)
CODE = re.compile(r"^(```|~~~).*?(?:^\1|\Z)|`[^`\n]+`", re.DOTALL | re.MULTILINE)
FENCE = re.compile(r"^\s*(```|~~~)")
HEADING = re.compile(r"^#{1,6}\s+(.+?)\s*#*$")
TAG = re.compile(r"(?<![\w/#&])#([\w/-]*[^\W\d][\w/-]*)")
WIKILINK = re.compile(r"\[\[([^\]|#^]+)[^\]]*\]\]")
MARKDOWN_LINK = re.compile(r"\]\((?!\w+://)([^)#]+?\.md)(?:#[^)]*)?\)")


class ObsidianVault:
    """Reads the Markdown notes of an Obsidian vault. It has no way to write."""

    def __init__(self, root: Path) -> None:
        self._root = root

    def scan(self) -> dict[str, FileStamp]:
        if not self._root.is_dir():
            raise NotesError(f"Notes folder not found: {self._root}")
        found: dict[str, FileStamp] = {}
        for folder, subfolders, files in os.walk(self._root):
            # Hidden folders hold settings, deleted notes and Git history.
            subfolders[:] = [name for name in subfolders if not name.startswith(".")]
            for name in files:
                file = Path(folder, name)
                if (
                    name.startswith(".")
                    or file.suffix.lower() != ".md"
                    or file.is_symlink()
                ):
                    continue
                try:
                    stat = file.stat()
                except FileNotFoundError:
                    continue
                
                path = file.relative_to(self._root).as_posix()
                found[path] = FileStamp(stat.st_mtime_ns, stat.st_size)
                
        return found


    def read(self, path: str) -> Note:
        
        raw = (self._root / path).read_text(encoding="utf-8-sig")
        
        return parse_note(path, raw)


def parse_note(path: str, raw: str) -> Note:
    
    raw = raw.replace("\r\n", "\n")
    properties, body = _split_frontmatter(raw)
    without_code = CODE.sub(" ", body)
    location = PurePosixPath(path)
    folder = location.parent.as_posix()
    
    tags = {_clean_tag(tag) for tag in _property_tags(properties)}
    tags |= {_clean_tag(tag) for tag in TAG.findall(without_code)}
    
    return Note(
        info=NoteInfo(
            path=path,
            title=location.stem,
            folder="" if folder == "." else folder,
            tags=tuple(sorted(tags - {""})),
        ),
        links=_links(raw[: len(raw) - len(body)] + without_code),
        sections=_sections(body),
        raw=raw,
    )


def link_key(target: str) -> str:
    """Obsidian ignores case in links; file systems disagree about accents."""
    cleaned = target.strip().rstrip("\\").strip().removesuffix(".md").lstrip("./")
    
    return unicodedata.normalize("NFC", cleaned).casefold()


def _split_frontmatter(raw: str) -> tuple[dict, str]:
    match = FRONTMATTER.match(raw)
    if not match:
        return {}, raw
    try:
        properties = yaml.safe_load(match[1])
    except yaml.YAMLError:
        properties = None
        
    return properties if isinstance(properties, dict) else {}, raw[match.end() :]


def _property_tags(properties: dict) -> list[str]:
    value = properties.get("tags") or properties.get("tag") or []
    if isinstance(value, str):
        return re.split(r"[,\s]+", value)
    
    return [str(tag) for tag in value] if isinstance(value, list) else [str(value)]


def _clean_tag(tag: str) -> str:
    
    return tag.strip().strip("#/").lower()


def _links(text: str) -> tuple[str, ...]:
    targets = WIKILINK.findall(text)
    targets += [unquote(target) for target in MARKDOWN_LINK.findall(text)]
    
    return tuple(sorted({link_key(target) for target in targets} - {""}))


def _sections(body: str) -> tuple[Section, ...]:
    sections: list[Section] = []
    heading = ""
    lines: list[str] = []
    in_code = False

    def close() -> None:
        text = "\n".join(lines).strip()
        sections.extend(Section(heading, part) for part in _split_text(text))
        lines.clear()

    for line in body.split("\n"):
        if FENCE.match(line):
            in_code = not in_code
        match = None if in_code else HEADING.match(line)
        if match:
            close()
            heading = match[1]
        else:
            lines.append(line)
    close()
    # A note without text can still be found by its title.
    return tuple(sections) or (Section(heading, ""),)


def _split_text(text: str) -> list[str]:
    parts: list[str] = []
    current = ""
    for word in re.findall(r"\S+\s*", text):
        for start in range(0, len(word), MAX_SECTION_CHARS):
            piece = word[start : start + MAX_SECTION_CHARS]
            if len(current) + len(piece) > MAX_SECTION_CHARS:
                parts.append(current.strip())
                current = ""
            current += piece
    if current.strip():
        parts.append(current.strip())
        
    return parts
