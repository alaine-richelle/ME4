"""Explicit, bounded spreadsheet questions against an operator-selected workbook."""
import asyncio
import os
import re

from .errors import user_error


async def answer_spreadsheet(question):
    """Return None for unrelated speech, otherwise a deterministic cited result."""
    if not re.match(r'^\s*spreadsheet\b', question, re.I):
        return None
    match = re.fullmatch(
        r'\s*spreadsheet\s+(lookup|count|sum)\s+(.{1,100}?)(?:\s+where\s+(.{1,100}?)\s+equals\s+(.{1,150}?))?[?.! ]*',
        question, re.I,
    )
    if not match:
        return ('Use spreadsheet lookup, count or sum followed by a column, optionally followed by where, a column, equals, and a value.', [])
    archive = os.getenv('ME4_SHEET_ARCHIVE', '').strip()
    member = os.getenv('ME4_SHEET_FILE', '').strip()
    sheet = os.getenv('ME4_SHEET_NAME', '').strip()
    if not all((archive, member, sheet)):
        return ('Spreadsheet voice lookup is not configured. Set the archive, workbook and sheet in the trusted settings file; see SETUP.md.', [])
    from .sheets import query_sheet
    operation, column, match_column, match_value = match.groups()
    try:
        result = await asyncio.to_thread(query_sheet, archive, member, sheet, operation.lower(), column.strip(),
                                         match_column.strip() if match_column else None,
                                         match_value.strip() if match_value else None)
    except Exception as exc:
        return ('Spreadsheet lookup failed. ' + user_error(exc), [])
    cells = [item['cell'] for item in result['matches']] if operation.lower() == 'lookup' else result['cells']
    if not cells:
        return ('No nonempty spreadsheet cells matched that request.', [])
    if len(cells) > 20:
        return ('Too many spreadsheet cells matched to read safely. Add a more specific where condition.', [])
    sources = [f'[E{i}] {member}, {sheet}, cell {cell}' for i, cell in enumerate(cells, 1)]
    if operation.lower() == 'lookup':
        parts = []
        for i, item in enumerate(result['matches'], 1):
            value = re.sub(r'\s+', ' ', str(item['value'])).replace('[', '〔').replace(']', '〕')
            if len(value) > 120:
                return ('A matching cell is too long to read safely. Use the terminal spreadsheet command to inspect it.', [])
            parts.append(f'{value} [E{i}].')
        return ' '.join(parts), sources
    labels = ' '.join(f'[E{i}]' for i in range(1, len(cells) + 1))
    return f"Spreadsheet {operation.lower()}: {result['value']} {labels}.", sources
