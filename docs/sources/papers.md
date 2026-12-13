# Papers · card index across PyPDF2 releases

Checked on 2026-12-13. The pinned package releases are
[PyPDF2 1.28.6](https://pypi.org/project/PyPDF2/1.28.6/) (2022-09-08) and
[PyPDF2 3.0.1](https://pypi.org/project/PyPDF2/3.0.1/) (2022-12-31).

## API change

The [1.28.6 writer](https://github.com/py-pdf/pypdf/blob/1.28.6/PyPDF2/_writer.py)
accepts a bookmark parent and positional view parameters. The job gives a card
the horizontal fit mode `/FitH` and a vertical coordinate. The
[1.28.6 reader](https://github.com/py-pdf/pypdf/blob/1.28.6/PyPDF2/_reader.py)
returns a nested `outlines` list and resolves destinations to page indices.

The [3.0 release notes](https://pypdf2.readthedocs.io/en/3.x/meta/CHANGELOG.html)
flag breaking changes to deprecations and zoom arguments. The
[3.x writer](https://pypdf2.readthedocs.io/en/3.x/_modules/PyPDF2/_writer.html#PdfWriter.add_bookmark)
and [reader](https://pypdf2.readthedocs.io/en/3.x/_modules/PyPDF2/_reader.html)
retain old names that raise errors on use. The new equivalents are
`add_outline_item` with a [Fit](https://pypdf2.readthedocs.io/en/3.x/modules/Fit.html)
object and the singular `outline` property. The
[destination](https://pypdf2.readthedocs.io/en/3.x/modules/Destination.html)
exposes the saved top coordinate.

## Application choices

Each synthetic tray contains sheet dimensions and ordered tabs of card titles,
one-based pages and offsets measured down from the top. The job writes blank
pages and bookmarks to a memory stream, reopens it and reports child destinations
in tab order. All coordinates are whole points on unrotated pages. There are
no scans, external PDFs, images, OCR or persistent documents.

Tray assignments, margin preferences, the independent proof-width task and
all sample data are invented for this exercise. Expected indices come from
hand-calculated layouts. Only the returned JSON is observable to the grader.
