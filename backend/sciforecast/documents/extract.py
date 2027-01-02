"""Extraction (F06), nettoyage, segmentation par section et découpage en fragments.

PyMuPDF lit le texte page par page. Les titres de section sont repérés par une heuristique
(titres usuels, éventuellement numérotés). La bibliographie est retirée : elle n'apporte pas
de constats et brouillerait la recherche.
"""

import re
from dataclasses import dataclass

import pymupdf

from .models import Chunk, ContentLevel

_SECTION_NAMES = (
    "abstract", "introduction", "background", "related work", "related works", "literature review",
    "method", "methods", "methodology", "materials and methods", "approach", "proposed method",
    "experiments", "experimental setup", "experimental results", "evaluation", "results",
    "results and discussion", "discussion", "analysis", "case study", "limitations",
    "threats to validity", "future work", "future directions", "open challenges", "challenges",
    "conclusion", "conclusions", "conclusion and future work", "conclusions and future work",
    "summary", "references", "bibliography", "acknowledgments", "acknowledgements", "appendix",
)
_STOP_SECTIONS = {"references", "bibliography", "acknowledgments", "acknowledgements"}
_HEADING_RE = re.compile(
    r"^\s*(?:(?:\d+|[IVX]+)[.)]?\s*)?(" + "|".join(re.escape(n) for n in sorted(_SECTION_NAMES, key=len, reverse=True))
    + r")\s*:?\s*$",
    re.IGNORECASE,
)


@dataclass
class Block:
    section: str
    page: int | None
    text: str


_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def clean_text(text: str) -> str:
    # Caractères de contrôle laissés par certaines polices PDF : invisibles, ils cassent le JSON des citations.
    text = _CONTROL.sub(" ", text)
    text = text.replace("\u00ad", "")                 # traits d'union conditionnels
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)       # mots coupés en fin de ligne
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def pdf_to_blocks(path: str) -> tuple[list[Block], int]:
    blocks: list[Block] = []
    section = "body"
    with pymupdf.open(path) as doc:
        n_pages = doc.page_count
        for page_index, page in enumerate(doc, start=1):
            buf: list[str] = []
            for line in page.get_text("text").splitlines():
                m = _HEADING_RE.match(line)
                if m:
                    if buf:
                        blocks.append(Block(section, page_index, clean_text("\n".join(buf))))
                        buf = []
                    section = m.group(1).lower()
                    continue
                if section in _STOP_SECTIONS:
                    continue
                buf.append(line)
            if buf:
                blocks.append(Block(section, page_index, clean_text("\n".join(buf))))
    return [b for b in blocks if b.text and b.section not in _STOP_SECTIONS], n_pages


def split_spans(text: str, size: int, overlap: int) -> list[tuple[int, int]]:
    """Positions (début, fin) des morceaux de `text`, coupés aux limites de phrase si possible."""
    if not text:
        return []
    if len(text) <= size:
        return [(0, len(text))]
    spans: list[tuple[int, int]] = []
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            cut = text.rfind(". ", start + size // 2, end)
            if cut != -1:
                end = cut + 1
            else:
                space = text.rfind(" ", start + size // 2, end)
                if space != -1:
                    end = space
        spans.append((start, end))
        if end >= len(text):
            break
        raw_start = max(end - overlap, start + 1)
        if raw_start > 0 and raw_start < len(text) and not text[raw_start - 1].isspace():
            ws = text.rfind(" ", start + 1, raw_start)
            if ws != -1:
                next_start = ws + 1
            else:
                ws_after = text.find(" ", raw_start, end)
                next_start = ws_after + 1 if ws_after != -1 else raw_start
        else:
            next_start = raw_start
        # Ignorer les espaces de tête éventuels et garantir une progression stricte.
        while next_start < len(text) and text[next_start].isspace():
            next_start += 1
        start = max(next_start, start + 1)
    return spans


def split_text(text: str, size: int, overlap: int) -> list[str]:
    text = " ".join(text.split())
    return [p for p in (text[a:b].strip() for a, b in split_spans(text, size, overlap)) if p]


def blocks_to_chunks(paper_id: str, blocks: list[Block], level: ContentLevel,
                     size: int, overlap: int, min_chars: int = 80) -> list[Chunk]:
    """Regroupe les blocs consécutifs d'une même section, puis découpe.
    Chaque fragment garde les pages qu'il couvre réellement (page_start, page_end)."""
    groups: list[tuple[str, str, list[tuple[int, int | None]]]] = []  # section, texte, [(position, page)]
    for b in blocks:
        norm = " ".join(b.text.split())
        if not norm:
            continue
        if groups and groups[-1][0] == b.section:
            sec, txt, marks = groups[-1]
            marks.append((len(txt) + 1, b.page))
            groups[-1] = (sec, txt + " " + norm, marks)
        else:
            groups.append((b.section, norm, [(0, b.page)]))

    def page_at(marks: list[tuple[int, int | None]], pos: int) -> int | None:
        page = marks[0][1]
        for offset, p in marks:
            if offset > pos:
                break
            page = p
        return page

    chunks: list[Chunk] = []
    for section, txt, marks in groups:
        for a, b in split_spans(txt, size, overlap):
            piece = txt[a:b].strip()
            if len(piece) < min_chars:
                continue
            chunks.append(Chunk(chunk_id=f"{paper_id}:c{len(chunks) + 1:04d}", paper_id=paper_id, section=section,
                                page_start=page_at(marks, a), page_end=page_at(marks, max(a, b - 1)),
                                content_level=level, text=piece))
    return chunks


def abstract_to_chunks(paper_id: str, abstract: str, size: int, overlap: int) -> list[Chunk]:
    return blocks_to_chunks(paper_id, [Block("abstract", None, clean_text(abstract))], "abstract", size, overlap,
                            min_chars=1)
