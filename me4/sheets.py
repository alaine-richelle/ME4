"""Read-only, deterministic spreadsheet lookup and aggregation from a ZIP."""
import io
from pathlib import PurePosixPath
import stat
import zipfile
from .documents import MAX_FILE, check_office_container


def query_sheet(archive, member, sheet, operation, column, match_column=None, match_value=None):
    from openpyxl import load_workbook
    from openpyxl.utils import get_column_letter
    path=PurePosixPath(member)
    if not member or path.is_absolute() or '..' in path.parts or '\\' in member or path.suffix.lower() != '.xlsx':
        raise ValueError('Choose a safe XLSX member name from the archive')
    if (match_column is None) != (match_value is None):
        raise ValueError('Provide both a match column and a match value')
    if operation not in ('lookup','count','sum'):
        raise ValueError('Operation must be lookup, count or sum')
    with zipfile.ZipFile(archive) as z:
        matches=[x for x in z.infolist() if x.filename==member]
        if len(matches)!=1: raise ValueError('Workbook is missing or duplicated in the archive')
        entry=matches[0]
        if stat.S_ISLNK(entry.external_attr >> 16) or entry.file_size>MAX_FILE or (entry.compress_size and entry.file_size/entry.compress_size>200):
            raise ValueError('Workbook exceeds safety limits or is a symbolic link')
        data=z.read(entry)
    check_office_container(data)
    values=load_workbook(io.BytesIO(data),read_only=True,data_only=True)
    formulas=load_workbook(io.BytesIO(data),read_only=True,data_only=False)
    try:
        if sheet not in values.sheetnames: raise ValueError('Worksheet not found')
        ws, fs=values[sheet],formulas[sheet]
        value_rows=ws.iter_rows(); formula_rows=fs.iter_rows()
        try: headers=next(value_rows); next(formula_rows)
        except StopIteration: raise ValueError('Worksheet is empty') from None
        def index(name):
            indices=[i for i,c in enumerate(headers) if c.value is not None and str(c.value).strip().casefold()==name.strip().casefold()]
            if len(indices)!=1: raise ValueError('Column header missing or ambiguous: '+name)
            return indices[0]
        target=index(column); match=index(match_column) if match_column else None
        selected=[]
        for row_no,(vr,fr) in enumerate(zip(value_rows,formula_rows),2):
            if match is not None:
                if fr[match].data_type == 'f' and vr[match].value is None:
                    raise ValueError(f'Missing cached formula value at {get_column_letter(match+1)}{row_no}; recalculate the workbook first')
                match_cell = vr[match].value
                if str('' if match_cell is None else match_cell).strip().casefold()!=match_value.strip().casefold(): continue
            cell=vr[target]; reference=f'{get_column_letter(target+1)}{row_no}'
            if fr[target].data_type == 'f' and cell.value is None:
                raise ValueError(f'Missing cached formula value at {reference}; recalculate the workbook first')
            if cell.value is None: continue
            selected.append({'cell':reference,'value':cell.value})
        if operation=='lookup':
            return {'file':member,'sheet':sheet,'operation':operation,'matches':selected}
        if operation=='count':
            return {'file':member,'sheet':sheet,'operation':operation,'value':len(selected),'cells':[x['cell'] for x in selected]}
        if any(isinstance(x['value'],bool) or not isinstance(x['value'],(int,float)) for x in selected):
            raise ValueError('Sum column contains non-numeric values in selected rows')
        return {'file':member,'sheet':sheet,'operation':operation,'value':sum(x['value'] for x in selected),'cells':[x['cell'] for x in selected]}
    finally:
        values.close(); formulas.close()
