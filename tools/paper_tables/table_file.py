"""Write a generated table body into its file in paper/01_overleaf/tables/.

Since 2026-11-16 (team lead: "all the table related stuff should go inside tex file not only the tabular one") each
table file holds the whole float: placement, caption, label, sizing and the tabular. Only the part between the two
marker lines is generated; everything around it is written by hand and kept.
"""
from pathlib import Path

BEGIN = '% --- generated body: begin (do not edit by hand) ---'
END = '% --- generated body: end ---'


def write_table(path, body):
    """Put body (ending in a newline) between the markers of path; write only on a change (olcli push timestamps)."""
    path = Path(path)
    old = path.read_text(encoding='utf8') if path.exists() else ''
    if BEGIN not in old:
        raise SystemExit(f'{path}: no generated-body markers; the file must hold the whole table float')
    head, rest = old.split(BEGIN, 1)
    tail = rest.split(END, 1)[1]
    new = f'{head}{BEGIN}\n{body}{END}{tail}'
    if new != old:
        path.write_text(new, encoding='utf8', newline='\n')


if __name__ == '__main__':  # self-check
    import tempfile
    p = Path(tempfile.mkdtemp()) / 't.tex'
    p.write_text(f'\\begin{{table}}\n\\caption{{c}}\n{BEGIN}\nold\n{END}\n\\end{{table}}\n', encoding='utf8')
    write_table(p, 'new\n')
    assert p.read_text(encoding='utf8') == f'\\begin{{table}}\n\\caption{{c}}\n{BEGIN}\nnew\n{END}\n\\end{{table}}\n'
    print('ok')
