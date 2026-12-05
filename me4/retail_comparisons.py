"""Bounded, read-only comparisons for explicitly configured retail workbooks."""
import io
import os
from pathlib import PurePosixPath
import re
import stat
import zipfile
from decimal import Decimal, InvalidOperation

from .documents import MAX_FILE, check_office_container


def _safe_name(value):
    if not isinstance(value, str) or not value.strip(): raise ValueError('Missing name')
    name = re.sub(r"\s+", " ", value.strip()).replace("[", "〔").replace("]", "〕")
    if len(name) > 120 or any(ord(c) < 32 for c in name): raise ValueError('Invalid name')
    return name


def _number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise ValueError('A required numeric cell is blank or invalid')
    try:
        n = Decimal(str(value))
        if not n.is_finite(): raise ValueError('Non-finite numeric value')
        return n
    except InvalidOperation as exc:
        raise ValueError('Invalid numeric cell') from exc


def _workbook(archive, member):
    from openpyxl import load_workbook
    path = PurePosixPath(member)
    if not member or path.is_absolute() or '..' in path.parts or '\\' in member or path.suffix.lower() != '.xlsx':
        raise ValueError('Choose a safe XLSX archive member')
    with zipfile.ZipFile(archive) as z:
        entries = [x for x in z.infolist() if x.filename == member]
        if len(entries) != 1: raise ValueError('Workbook missing or duplicated')
        e = entries[0]
        if stat.S_ISLNK(e.external_attr >> 16) or e.file_size > MAX_FILE or (e.compress_size and e.file_size / e.compress_size > 200):
            raise ValueError('Unsafe workbook')
        data = z.read(e)
    check_office_container(data)
    return (load_workbook(io.BytesIO(data), read_only=True, data_only=True),
            load_workbook(io.BytesIO(data), read_only=True, data_only=False))


def _columns(sheet, names):
    headers = next(sheet.iter_rows(max_row=1), ())
    result = []
    for name in names:
        found = [i for i, c in enumerate(headers) if str(c.value or '').strip().casefold() == name.casefold()]
        if len(found) != 1: raise ValueError('Required column missing or ambiguous')
        result.append(found[0])
    return result


def compare(archive, member, kind):
    values, formulas = _workbook(archive, member)
    try:
        sheet = 'Inventory' if kind == 'revenue' else 'Suppliers'
        if sheet not in values.sheetnames: raise ValueError('Required worksheet missing')
        ws, fs = values[sheet], formulas[sheet]
        if (ws.max_row or 0) > 10000 or (ws.max_column or 0) > 256: raise ValueError('Worksheet too large')
        names = (['Category', 'Unit Price (PHP)', 'Units Sold (30d)'] if kind == 'revenue' else
                 ['Name', 'Payment Terms (days)', 'Delivery Cycle', 'Rating (1-5)'])
        cols = _columns(ws, names)
        rows = []
        for vr, fr in zip(ws.iter_rows(min_row=2), fs.iter_rows(min_row=2)):
            if all(vr[i].value is None and fr[i].value is None for i in cols): continue
            if any(fr[i].data_type == 'f' and vr[i].value is None for i in cols):
                raise ValueError('A required formula has no cached value')
            rows.append([vr[i] for i in cols])
        if not rows: raise ValueError('Worksheet has no data rows')
        if kind == 'revenue':
            totals = {}
            for cat, price, units in rows:
                category = _safe_name(cat.value)
                p, u = _number(price.value), _number(units.value)
                if p < 0 or u < 0: raise ValueError('Negative input needs review')
                totals[category] = totals.get(category, Decimal(0)) + p*u
            maximum = max(totals.values())
            winners = sorted(k for k, v in totals.items() if v == maximum)
            spans = ', '.join(f'{ws.cell(1, i+1).column_letter}2:{ws.cell(1, i+1).column_letter}{ws.max_row}' for i in cols)
            return ('Estimated 30-day revenue, calculated as listed unit price times units sold, is highest for ' +
                    ', '.join(winners) + f' at PHP {maximum:,.2f} [E1]. Actual revenue may differ if sale prices or discounts changed.',
                    [f'[E1] {member}, {sheet}, columns {spans}; all nonempty rows compared'])
        selected = []
        for name, term, cycle, rating in rows:
            if not isinstance(cycle.value, str) or not cycle.value.strip(): raise ValueError('Missing delivery cycle')
            score = _number(rating.value)
            if cycle.value.strip().casefold() == 'daily' and score >= Decimal('4.8'):
                _safe_name(name.value)
                days = _number(term.value)
                if days < 0: raise ValueError('Negative payment term')
                selected.append((name, term, cycle, rating, days))
        if not selected: return ('No supplier meets both criteria in the configured worksheet.', [])
        shortest = min(x[4] for x in selected)
        winners = [x for x in selected if x[4] == shortest]
        spans = ', '.join(f'{ws.cell(1, i+1).column_letter}2:{ws.cell(1, i+1).column_letter}{ws.max_row}' for i in cols)
        sources = [f'[E1] {member}, {sheet}, columns {spans}; all nonempty rows compared']
        sources += [f'[E{i}] {member}, {sheet}, cells {n.coordinate}, {t.coordinate}, {c.coordinate}, {r.coordinate}'
                    for i, (n,t,c,r,_) in enumerate(winners, 2)]
        desc = ', '.join(f'{_safe_name(n.value)} [E{i}]' for i, (n,*_) in enumerate(winners, 2))
        return (f'The shortest payment term is {shortest} days [E1], shared by {desc}.', sources)
    finally:
        values.close(); formulas.close()


def matching_kind(question):
    q = question.casefold()
    if re.search(r'\b(?:category|categories)\b', q) and 'revenue' in q and re.search(r'\b(?:30[ -]?day|30 days)\b', q) and re.search(r'\b(?:lead|leads|highest|largest|most|top)\b', q): return 'revenue'
    if 'supplier' in q and 'daily' in q and re.search(r'(?:\b4\.8\s*(?:plus|or (?:higher|more)|and (?:above|up))\b|\b(?:at least|minimum of|no less than)\s+4\.8\b)', q) and re.search(r'\b(?:shortest|lowest|smallest)\b', q) and 'payment' in q: return 'supplier'
    return None


async def answer_retail(question):
    kind = matching_kind(question)
    if not kind: return None
    archive, member = os.getenv('ME4_SHEET_ARCHIVE', ''), os.getenv('ME4_SHEET_FILE', '')
    if not archive or not member:
        return ('To compare all spreadsheet rows, configure the reference ZIP and workbook in the trusted settings file.', [])
    import asyncio
    try:
        return await asyncio.to_thread(compare, archive, member, kind)
    except (ValueError, OSError, KeyError, zipfile.BadZipFile):
        return ('I cannot reliably compare the workbook rows. Check the selected workbook, required columns, and missing or uncached values.', [])
