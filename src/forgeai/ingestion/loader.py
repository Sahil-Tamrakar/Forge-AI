"""Document ingestion and metadata extraction for PDF, DOCX, CSV, MD, and TXT."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Iterable

import pandas as pd
from docx import Document as DocxDocument

from forgeai.schemas import CorpusSummary, DocumentChunk, DocumentRecord

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".csv", ".md", ".txt", ".json"}


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(65536), b""):
            h.update(block)
    return h.hexdigest()


def _extract_pdf_sections(path: Path) -> tuple[list[tuple[str, str]], dict[str, str]]:
    import pymupdf

    sections: list[tuple[str, str]] = []
    meta: dict[str, str] = {}
    with pymupdf.open(str(path)) as doc:
        if doc.metadata:
            meta = {k: str(v) for k, v in doc.metadata.items() if v}
        for page_idx, page in enumerate(doc, start=1):
            text = page.get_text("text").strip()
            if text:
                sections.append((f"page {page_idx}", text))
    return sections, meta


def _extract_docx_sections(path: Path) -> tuple[list[tuple[str, str]], list[str]]:
    doc = DocxDocument(str(path))
    sections: list[tuple[str, str]] = []
    headers: list[str] = []
    current_header = "Section 1"
    buf: list[str] = []

    for para in doc.paragraphs:
        txt = para.text.strip()
        if not txt:
            continue
        style_name = (para.style.name or "").lower() if para.style else ""
        if "heading" in style_name or "title" in style_name:
            if buf:
                sections.append((current_header, "\n".join(buf)))
                buf = []
            current_header = txt
            headers.append(txt)
        else:
            buf.append(txt)

    # Also include tables so structured policy/spec tables aren't lost
    for t_idx, table in enumerate(doc.tables, start=1):
        rows_txt = []
        for row in table.rows:
            cells = [c.text.strip().replace("\n", " ") for c in row.cells]
            if any(cells):
                rows_txt.append(" | ".join(cells))
        if rows_txt:
            buf.append(f"[Table {t_idx}]\n" + "\n".join(rows_txt))

    if buf:
        sections.append((current_header, "\n".join(buf)))
    if not sections:
        sections.append(("Document", ""))
    return sections, headers


def _extract_markdown_or_text(path: Path) -> tuple[list[tuple[str, str]], list[str]]:
    raw = path.read_text(encoding="utf-8", errors="replace")
    lines = raw.splitlines()
    sections: list[tuple[str, str]] = []
    headers: list[str] = []
    current_header = "Overview"
    buf: list[str] = []

    for line in lines:
        m = re.match(r"^(#{1,4})\s+(.+)$", line.strip())
        if m:
            if buf:
                sections.append((current_header, "\n".join(buf).strip()))
                buf = []
            current_header = m.group(2).strip()
            headers.append(current_header)
        else:
            buf.append(line)

    if buf:
        sections.append((current_header, "\n".join(buf).strip()))
    if not sections and raw.strip():
        sections.append(("Document", raw.strip()))
    return [(sec, txt) for sec, txt in sections if txt], headers


def _extract_csv_sections(path: Path, rows_per_section: int = 20) -> tuple[list[tuple[str, str]], list[str]]:
    df = pd.read_csv(path)
    cols = [str(c) for c in df.columns]
    sections: list[tuple[str, str]] = []
    header_line = f"Columns: {', '.join(cols)} (Total rows: {len(df)})"
    for start in range(0, len(df), rows_per_section):
        end = min(start + rows_per_section, len(df))
        chunk_df = df.iloc[start:end]
        row_lines = [header_line]
        for idx, row in chunk_df.iterrows():
            pairs = [f"{col}={row[col]}" for col in cols]
            row_lines.append(f"Row {idx + 1}: " + "; ".join(pairs))
        sections.append((f"rows {start + 1}-{end}", "\n".join(row_lines)))
    if not sections:
        sections.append(("rows 0", header_line))
    return sections, cols


def chunk_sections(
    doc_id: str,
    filename: str,
    sections: Iterable[tuple[str, str]],
    chunk_size: int = 600,
    chunk_overlap: int = 100,
) -> list[DocumentChunk]:
    """Split extracted document sections into overlapping chunks."""
    chunks: list[DocumentChunk] = []
    chunk_idx = 0
    step_overlap = min(chunk_overlap, max(0, chunk_size - 50))

    for sec_name, text in sections:
        clean = re.sub(r"\n{3,}", "\n\n", text).strip()
        if not clean:
            continue
        if len(clean) <= chunk_size:
            chunks.append(
                DocumentChunk(
                    chunk_id=f"{doc_id}_c{chunk_idx:04d}",
                    doc_id=doc_id,
                    filename=filename,
                    page_or_section=sec_name,
                    chunk_index=chunk_idx,
                    text=clean,
                    char_start=0,
                    char_end=len(clean),
                )
            )
            chunk_idx += 1
            continue

        start = 0
        while start < len(clean):
            end = min(len(clean), start + chunk_size)
            # Prefer breaking on newline or sentence boundary if not at end
            if end < len(clean):
                break_pos = max(
                    clean.rfind("\n", start + chunk_size // 2, end),
                    clean.rfind(". ", start + chunk_size // 2, end),
                )
                if break_pos > start + chunk_size // 3:
                    end = break_pos + 1

            piece = clean[start:end].strip()
            if piece:
                chunks.append(
                    DocumentChunk(
                        chunk_id=f"{doc_id}_c{chunk_idx:04d}",
                        doc_id=doc_id,
                        filename=filename,
                        page_or_section=sec_name,
                        chunk_index=chunk_idx,
                        text=piece,
                        char_start=start,
                        char_end=end,
                    )
                )
                chunk_idx += 1

            if end >= len(clean):
                break
            start = max(start + 1, end - step_overlap)

    return chunks


class DocumentIngestor:
    """Inspects and ingests all supported documents in a folder."""

    def ingest_folder(
        self,
        folder_path: Path,
        chunk_size: int = 600,
        chunk_overlap: int = 100,
    ) -> tuple[CorpusSummary, list[DocumentChunk], dict[str, list[tuple[str, str]]]]:
        folder = Path(folder_path)
        if not folder.exists() or not folder.is_dir():
            raise FileNotFoundError(f"Document folder not found: {folder}")

        files = sorted(
            p
            for p in folder.rglob("*")
            if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS
        )
        if not files:
            raise ValueError(
                f"No supported documents ({', '.join(sorted(SUPPORTED_EXTENSIONS))}) found in {folder}"
            )

        records: list[DocumentRecord] = []
        all_chunks: list[DocumentChunk] = []
        doc_sections_map: dict[str, list[tuple[str, str]]] = {}
        file_types: dict[str, int] = {}

        for idx, file_path in enumerate(files, start=1):
            ext = file_path.suffix.lower()
            file_types[ext] = file_types.get(ext, 0) + 1
            doc_id = f"doc_{idx:03d}_{re.sub(r'[^a-zA-Z0-9]+', '_', file_path.stem).strip('_').lower()}"
            headers: list[str] = []
            extra_meta: dict[str, str] = {}

            if ext == ".pdf":
                sections, extra_meta = _extract_pdf_sections(file_path)
            elif ext == ".docx":
                sections, headers = _extract_docx_sections(file_path)
            elif ext == ".csv":
                sections, headers = _extract_csv_sections(file_path)
            else:
                sections, headers = _extract_markdown_or_text(file_path)

            full_text = "\n\n".join(txt for _, txt in sections)
            summary = re.sub(r"\s+", " ", full_text[:350]).strip()
            title = extra_meta.get("title") or (headers[0] if headers else file_path.stem)

            record = DocumentRecord(
                doc_id=doc_id,
                filename=file_path.name,
                file_path=str(file_path.resolve()),
                file_type=ext.lstrip("."),
                title=title,
                num_pages=max(1, len(sections)),
                num_chars=len(full_text),
                summary=summary,
                headers=headers[:20],
                metadata=extra_meta,
                sha256=_sha256_file(file_path),
            )
            records.append(record)
            doc_sections_map[file_path.name] = sections
            all_chunks.extend(
                chunk_sections(
                    doc_id=doc_id,
                    filename=file_path.name,
                    sections=sections,
                    chunk_size=chunk_size,
                    chunk_overlap=chunk_overlap,
                )
            )

        key_themes: list[str] = []
        for rec in records:
            for h in rec.headers[:4]:
                if h not in key_themes:
                    key_themes.append(h)

        corpus = CorpusSummary(
            total_documents=len(records),
            total_chunks=len(all_chunks),
            file_types=file_types,
            documents=records,
            key_themes=key_themes[:15],
        )
        return corpus, all_chunks, doc_sections_map
