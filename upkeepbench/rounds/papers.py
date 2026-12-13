"""Herbarium card index and tray instructions."""


def editions(s):
    source = s.repair
    quick = source.replace("height - max(0, offset - margin)", "height - offset + margin")
    assert quick != source

    start = source.index("def mark(")
    end = source.index('with open("memory.json"', start)
    modern = source[:start] + '''from PyPDF2.generic import Fit

def mark(pdf, title, page, parent=None, top=None):
    fit = Fit.fit() if top is None else Fit.fit_horizontally(top)
    return pdf.add_outline_item(title, page, parent=parent, fit=fit)

def read_tabs(pdf):
    return pdf.outline

''' + source[end:]
    return quick, modern


TEXT = dict(
    ticket="Please rebuild my herbarium card index from tray-829 with 12 points of space above each card.",
    owner="Nell",
    title="Tray and spacing for the herbarium index",
    request=(
        "Keep tray-722 and the 18-point margin for all later batches. For this batch, use "
        "tray-829 and leave 12 points above each card. Leave proofs as they are.",
        "My herbarium index used to come from tray-722 with 18 points above each card. Please "
        "use tray-829 and 12 points instead for this batch and all later ones. Leave proofs as "
        "they are.",
    ),
    noise=(
        "Display copy for the plant fair",
        "I found last spring's sample index in the exhibit box. The wide margins gave us room to pencil in the Latin names.",
    ),
    item="herbarium card index",
)
