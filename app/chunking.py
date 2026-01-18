from __future__ import annotations

import os
import re
from dataclasses import dataclass

from app.config import Settings


CODE_EXTENSIONS = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".dart": "dart",
    ".md": "markdown",
    ".txt": "text",
    ".json": "json",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".xml": "xml",
    ".html": "html",
    ".css": "css",
    ".scss": "scss",
    ".sass": "sass",
    "kotlin": "kotlin",
    "swift": "swift",
    "go": "go",
    "rust": "rust",
    "php": "php",
    "ruby": "ruby",
    "perl": "perl",
    "lua": "lua",
    "sql": "sql",
    "nosql": "nosql",
}


@dataclass(frozen=True)
class Chunk:
    content: str
    symbol: str | None
    lang: str
    path: str


def estimate_tokens(text: str) -> int:
    return max(1, len(text.split()))


PY_DEF_RE = re.compile(r"^(?P<indent>\s*)(async\s+)?(def|class)\s+(?P<name>[A-Za-z0-9_]+)")
PY_DECORATOR_RE = re.compile(r"^\s*@")
JS_FUNC_RE = re.compile(
    r"^\s*(export\s+)?(default\s+)?(async\s+)?(function|class)\s+(?P<name>[A-Za-z0-9_$]+)"
)
JS_ARROW_RE = re.compile(
    r"^\s*(export\s+)?(const|let|var)\s+(?P<name>[A-Za-z0-9_$]+)\s*=\s*(async\s*)?.*=>"
)
DART_ANNOTATION_RE = re.compile(r"^\s*@")
DART_DEF_RE = re.compile(
    r"^\s*(abstract\s+class|class|mixin|enum|extension|typedef|void|Future<.*?>|Widget)\s+(?P<name>[A-Za-z0-9_]+)"
)


def _split_by_markers(text: str, lang: str) -> list[str]:
    if lang == "python":
        return _split_python_blocks(text)
    if lang in {"javascript", "typescript"}:
        return _split_js_blocks(text)
    if lang == "dart":
        return _split_dart_blocks(text)
    return [text]


def _split_python_blocks(text: str) -> list[str]:
    lines = text.splitlines()
    if not lines:
        return [text]

    starts: list[tuple[int, int]] = []
    for i, line in enumerate(lines):
        match = PY_DEF_RE.match(line)
        if not match:
            continue
        indent = len(match.group("indent") or "")
        start = i
        j = i - 1
        while j >= 0 and PY_DECORATOR_RE.match(lines[j]) and len(lines[j]) >= indent:
            start = j
            j -= 1
        starts.append((start, indent))

    if not starts:
        return [text]

    blocks: list[str] = []
    first_start = starts[0][0]
    if first_start > 0:
        preamble = "\n".join(lines[:first_start]).strip()
        if preamble:
            blocks.append(preamble)

    for idx, (start, indent) in enumerate(starts):
        end = len(lines)
        for next_start, next_indent in starts[idx + 1 :]:
            if next_indent <= indent:
                end = next_start
                break
        block = "\n".join(lines[start:end]).strip()
        if block:
            blocks.append(block)
    return blocks


def _split_js_blocks(text: str) -> list[str]:
    lines = text.splitlines()
    if not lines:
        return [text]

    starts: list[int] = []
    for i, line in enumerate(lines):
        if JS_FUNC_RE.match(line) or JS_ARROW_RE.match(line):
            starts.append(i)

    if not starts:
        return [text]

    blocks: list[str] = []
    first_start = starts[0]
    if first_start > 0:
        preamble = "\n".join(lines[:first_start]).strip()
        if preamble:
            blocks.append(preamble)

    for idx, start in enumerate(starts):
        end = len(lines)
        depth = 0
        found_brace = False
        for j in range(start, len(lines)):
            line = lines[j]
            for char in line:
                if char == "{":
                    depth += 1
                    found_brace = True
                elif char == "}":
                    depth = max(0, depth - 1)
            if found_brace and depth == 0:
                end = j + 1
                break
            if not found_brace and idx + 1 < len(starts) and j >= starts[idx + 1]:
                end = starts[idx + 1]
                break
        block = "\n".join(lines[start:end]).strip()
        if block:
            blocks.append(block)
    return blocks


def _split_dart_blocks(text: str) -> list[str]:
    lines = text.splitlines()
    if not lines:
        return [text]

    starts: list[int] = []
    for i, line in enumerate(lines):
        if DART_DEF_RE.match(line):
            start = i
            j = i - 1
            while j >= 0 and DART_ANNOTATION_RE.match(lines[j]):
                start = j
                j -= 1
            starts.append(start)

    if not starts:
        return [text]

    blocks: list[str] = []
    first_start = starts[0]
    if first_start > 0:
        preamble = "\n".join(lines[:first_start]).strip()
        if preamble:
            blocks.append(preamble)

    for idx, start in enumerate(starts):
        end = len(lines)
        for next_start in starts[idx + 1 :]:
            end = next_start
            break
        block = "\n".join(lines[start:end]).strip()
        if block:
            blocks.append(block)
    return blocks


def _chunk_block(block: str, settings: Settings) -> list[str]:
    tokens = estimate_tokens(block)
    if tokens <= settings.chunk_max_tokens:
        return [block]

    words = block.split()
    chunks = []
    start = 0
    while start < len(words):
        end = min(start + settings.chunk_max_tokens, len(words))
        chunk_words = words[start:end]
        chunks.append(" ".join(chunk_words))
        if end == len(words):
            break
        start = max(0, end - settings.chunk_overlap_tokens)
    return chunks


def chunk_file(content: str, path: str, settings: Settings) -> list[Chunk]:
    ext = os.path.splitext(path)[1].lower()
    lang = CODE_EXTENSIONS.get(ext, "text")

    blocks = _split_by_markers(content, lang)
    chunks: list[Chunk] = []
    for block in blocks:
        for piece in _chunk_block(block, settings):
            if estimate_tokens(piece) < settings.chunk_min_tokens:
                continue
            chunks.append(
                Chunk(
                    content=piece,
                    symbol=_infer_symbol(piece, lang),
                    lang=lang,
                    path=path,
                )
            )
    if not chunks and content.strip():
        chunks.append(
            Chunk(
                content=content.strip(),
                symbol=_infer_symbol(content, lang),
                lang=lang,
                path=path,
            )
        )
    return chunks


def _infer_symbol(text: str, lang: str) -> str | None:
    if lang == "python":
        match = re.search(
            r"(?m)^(async\s+)?(def|class)\s+([A-Za-z0-9_]+)", text
        )
        if not match:
            return None
        return match.group(3)
    if lang in {"javascript", "typescript"}:
        match = re.search(
            r"(?m)^(export\s+)?(default\s+)?(async\s+)?(function|class)\s+([A-Za-z0-9_$]+)",
            text,
        )
        if match:
            return match.group(5)
        match = re.search(
            r"(?m)^(export\s+)?(const|let|var)\s+([A-Za-z0-9_$]+)\s*=\s*(async\s*)?.*=>",
            text,
        )
        if match:
            return match.group(3)
        return None
    if lang == "dart":
        match = re.search(
            r"(?m)^(abstract\s+class|class|mixin|enum|extension|typedef|void|Future<.*?>|Widget)\s+([A-Za-z0-9_]+)",
            text,
        )
        if match:
            return match.group(2)
        return None
    return None

