"""Bounded archive ingestion and local evidence retrieval."""
from __future__ import annotations
import csv
from contextlib import closing
import io
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import sqlite3
import stat
import tempfile
import zipfile

MAX_FILES = 500
MAX_FILE = 20 * 1024 * 1024
MAX_TOTAL = 100 * 1024 * 1024
SUPPORTED = {'.txt', '.md', '.csv', '.pdf', '.docx', '.pptx', '.xlsx'}
TOKEN = re.compile(r"[^\W_]+", re.UNICODE)


def check_office_container(data):
    """Bound expansion of untrusted Office ZIP containers before parsing."""
    with zipfile.ZipFile(io.BytesIO(data)) as inner:
        entries = inner.infolist()
        if len(entries) > 5000 or sum(x.file_size for x in entries) > MAX_TOTAL:
            raise ValueError('Office container expansion limit exceeded')
        if any(x.file_size > MAX_FILE or (x.compress_size and x.file_size / x.compress_size > 200) for x in entries):
            raise ValueError('Office container member limit exceeded')


def read_units(name: str, data: bytes):
    ext = Path(name).suffix.lower()
    if ext in {'.docx', '.pptx', '.xlsx'}:
        check_office_container(data)
    if ext in {'.txt', '.md'}:
        return [('text', data.decode('utf-8-sig'))]
    if ext == '.csv':
        rows = list(csv.reader(io.StringIO(data.decode('utf-8-sig'))))
        if not rows:
            return [('rows 1-1', '')]
        header = ' | '.join(rows[0])
        if len(rows) == 1:
            return [('row 1', header)]
        units, batch, size, first = [], [], len(header), None
        for i in range(1, len(rows)):
            line = f'Row {i+1}: ' + ' | '.join(rows[i])
            if batch and (len(batch) >= 20 or size + len(line) > 1050):
                units.append((f'header row 1, rows {first}-{i}', 'Header: ' + header + '\n' + '\n'.join(batch)))
                batch, size, first = [], len(header), None
            if first is None: first = i + 1
            batch.append(line); size += len(line)
        if batch:
            units.append((f'header row 1, rows {first}-{len(rows)}', 'Header: ' + header + '\n' + '\n'.join(batch)))
        return units
    if ext == '.pdf':
        # Avoid passing arbitrary non-PDF bytes to parsers that log header bytes.
        if b'%PDF-' not in data[:1024]:
            raise ValueError('Invalid PDF header')
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(data))
        units = []
        for i in range(len(reader.pages)):
            try:
                units.append((f'page {i+1}', reader.pages[i].extract_text() or ''))
            except Exception:
                # Preserve other pages without logging document text or parser details.
                units.append((f'page {i+1} (extraction failed)', ''))
        return units
    if ext == '.docx':
        from docx import Document
        doc = Document(io.BytesIO(data))
        from docx.table import Table
        parts = []
        for block in doc.iter_inner_content():
            if isinstance(block, Table):
                parts.extend(' | '.join(c.text for c in row.cells) for row in block.rows)
            else:
                parts.append(block.text)
        return [('document', '\n'.join(parts))]
    if ext == '.pptx':
        from pptx import Presentation
        doc = Presentation(io.BytesIO(data))
        units = []
        for i, slide in enumerate(doc.slides):
            text = []
            for shape in slide.shapes:
                if shape.has_text_frame:
                    text.append(shape.text)
                if shape.has_table:
                    text.extend(' | '.join(cell.text for cell in row.cells) for row in shape.table.rows)
            units.append((f'slide {i+1}', '\n'.join(text)))
        return units
    if ext == '.xlsx':
        from openpyxl import load_workbook
        from openpyxl.utils import get_column_letter
        book = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        formulas = load_workbook(io.BytesIO(data), read_only=True, data_only=False)
        try:
            units = []
            for sheet in book:
                if (sheet.max_row or 0) > 10000 or (sheet.max_column or 0) > 256:
                    raise ValueError('Spreadsheet dimensions exceed indexing limits')
                values = sheet.iter_rows()
                expressions = formulas[sheet.title].iter_rows()
                try:
                    header, _ = next(values), next(expressions)
                except StopIteration:
                    units.append((f'sheet {sheet.title}', ''))
                    continue
                header_text = 'Columns: ' + ' | '.join(
                    f'{get_column_letter(i+1)}: {cell.value}' for i, cell in enumerate(header)
                    if cell.value is not None)
                batch, length, first = [], len(header_text), None
                def add_batch():
                    if batch:
                        units.append((f'sheet {sheet.title}, rows {first}-{last}', header_text + '\n' + '\n'.join(batch)))
                for row_number, (vr, fr) in enumerate(zip(values, expressions), 2):
                    cells = []
                    for i, (value, formula) in enumerate(zip(vr, fr)):
                        if formula.data_type == 'f' and value.value is None:
                            cells.append(f'{get_column_letter(i+1)}{row_number}: [formula result unavailable]')
                        elif value.value is not None:
                            cells.append(f'{get_column_letter(i+1)}{row_number}: {value.value}')
                    if not cells:
                        continue
                    row_text = ' | '.join(cells)
                    if batch and length + len(row_text) > 1050:
                        add_batch(); batch, length, first = [], len(header_text), None
                    if first is None: first = row_number
                    last = row_number
                    batch.append(row_text); length += len(row_text)
                add_batch()
                if not batch and not any(location.startswith(f'sheet {sheet.title}, rows ') for location, _ in units):
                    units.append((f'sheet {sheet.title}', header_text))
            return units
        finally:
            book.close(); formulas.close()
    raise ValueError('unsupported format')


def chunks(text, size=1200, overlap=200):
    text = text.strip()
    for start in range(0, len(text), size-overlap):
        part = text[start:start+size].strip()
        if part:
            yield part
        if start + size >= len(text):
            break


def ingest(archive: str, database: str):
    """Replace index atomically after a bounded, path-safe archive inspection."""
    records, report = [], []
    with zipfile.ZipFile(archive) as z:
        members = z.infolist()
        if len(members) > MAX_FILES:
            raise ValueError('ZIP contains too many entries')
        total = 0
        seen = set()
        for item in members:
            name = item.filename
            path = PurePosixPath(name)
            mode = item.external_attr >> 16
            if (not name or '\\' in name or path.is_absolute() or '..' in path.parts or ':' in path.parts[0] or stat.S_ISLNK(mode)):
                raise ValueError(f'Unsafe ZIP entry: {name!r}')
            if item.is_dir():
                continue
            if name in seen:
                raise ValueError(f'Duplicate ZIP entry: {name!r}')
            seen.add(name)
            total += item.file_size
            if item.file_size > MAX_FILE or total > MAX_TOTAL or (item.compress_size and item.file_size / item.compress_size > 200):
                raise ValueError('ZIP size or compression ratio limit exceeded')
            if path.suffix.lower() not in SUPPORTED:
                report.append({'file': name, 'status': 'unsupported'})
                continue
            try:
                data = z.read(item)
                units = read_units(name, data)
                count = 0
                empty = []
                for location, text in units:
                    if not text.strip():
                        empty.append(location)
                    for part in chunks(text):
                        records.append((name, location, part))
                        count += 1
                status = f'indexed {count} chunks' if count else 'unreadable or no extractable text (OCR may be required)'
                if empty and count:
                    status += '; empty or unreadable locations (OCR may be required): ' + ', '.join(empty)
                report.append({'file': name, 'status': status})
            except Exception as exc:
                report.append({'file': name, 'status': f'unreadable ({type(exc).__name__})'})
    if not records:
        raise ValueError('No extractable text; existing index was not replaced. Report: ' + json.dumps(report))
    target = Path(database)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=target.parent, prefix='.index-', suffix='.db')
    os.close(fd)
    try:
        with closing(sqlite3.connect(temp)) as db, db:
            db.execute('CREATE TABLE chunks (id INTEGER PRIMARY KEY, file TEXT, location TEXT, text TEXT)')
            db.executemany('INSERT INTO chunks(file, location, text) VALUES (?, ?, ?)', records)
        os.replace(temp, target)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)
    return report


def retrieve(database, question, limit=8):
    """Rank chunks using a local BM25-like lexical score; no model needed."""
    if not Path(database).is_file():
        raise FileNotFoundError('No index: run me4 ingest ARCHIVE first')
    with closing(sqlite3.connect(database)) as db:
        rows = db.execute('SELECT id, file, location, text FROM chunks').fetchall()
    query = set(TOKEN.findall(question.lower()))
    docs = [TOKEN.findall(r[3].lower()) for r in rows]
    df = {t: sum(t in d for d in docs) for t in query}
    avg = sum(map(len, docs)) / max(len(docs), 1) or 1
    scored = []
    for row, words in zip(rows, docs):
        score = 0
        for term in query:
            tf = words.count(term)
            if tf:
                score += math.log(1 + (len(rows)-df[term]+0.5)/(df[term]+0.5)) * tf * 2.2 / (tf + 1.2*(0.25+0.75*len(words)/avg))
        if score:
            scored.append((score, row))
    scored.sort(key=lambda x: (-x[0], x[1][0]))
    return [{'id': str(row[0]), 'file': row[1], 'location': row[2], 'text': row[3]} for _, row in scored[:limit]]


def retrieve_for_question(database, question, limit=8):
    """Interleave evidence for explicit question clauses; retain normal retrieval otherwise."""
    parts = [part.strip(' ,;?') for part in re.split(
        r'\s+and\s+(?=(?:who|what|when|where|why|how|which)\b)', question, flags=re.I)]
    if len(parts) < 2 or len(parts) > 4 or any(len(part) < 8 for part in parts):
        return retrieve(database, question, limit)
    groups = [retrieve(database, part, limit) for part in parts]
    result, seen = [], set()
    for depth in range(limit):
        for group in groups:
            if depth < len(group) and group[depth]['id'] not in seen:
                item = group[depth]
                seen.add(item['id'])
                result.append(item)
                if len(result) == limit:
                    return result
    return result
