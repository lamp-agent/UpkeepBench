"""Compatible editions for the workbook and reference-card jobs."""
from textwrap import indent as _indent


def sheets(s):
    source = s.files["skill.py"]
    job = source.index("job = json.load(")
    start = source.index("scope = book.sheetnames.index(", job)
    end = source.index("needed = {}", start)
    resolver = '''def resolve_name(book, name, tab):
    names = book.defined_names
    if tab is not None:
        local_names = getattr(book[tab], "defined_names", None)
        if local_names is None:
            local = names.get(name, book.sheetnames.index(tab))
        else:
            local = local_names.get(name)
        if local is not None:
            return local
    return names[name]

'''
    lookup = 'parts = resolve_name(book, "KitParts", pattern)\n\n'
    return source[:job] + resolver + source[job:start] + lookup + source[end:]


def papers(s):
    source = s.files["skill.py"]
    start = source.index("def mark(")
    end = source.index('with open("memory.json"', start)
    adapters = '''if hasattr(PdfWriter, "add_outline_item"):
    from PyPDF2.generic import Fit

    def mark(pdf, title, page, parent=None, top=None):
        if top is None:
            return pdf.add_outline_item(title, page, parent=parent)
        view = Fit.fit_horizontally(top)
        return pdf.add_outline_item(title, page, parent=parent, fit=view)

    def read_tabs(pdf):
        return pdf.outline
else:
'''
    return source[:start] + adapters + _indent(source[start:end], "    ") + source[end:]
