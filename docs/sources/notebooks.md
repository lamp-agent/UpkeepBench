# Observing notebook digest

Sources reviewed on 2026-12-13. The examples use Jupyter notebook format
versions 3.0 and 4.0. The version numbers refer to the serialized documents.

## Format evidence

| Source | Fields used in the fixture |
| --- | --- |
| [Jupyter's v3.0 schema](https://raw.githubusercontent.com/jupyter/nbformat/main/nbformat/v3/nbformat.v3.schema.json) | A notebook contains `worksheets` with individual `cells` lists. Code cells have `input`, `language` and `outputs`. A `pyout` result carries `prompt_number` and can include `text`. |
| [Jupyter's v4.0 schema](https://raw.githubusercontent.com/jupyter/nbformat/main/nbformat/v4/nbformat.v4.0.schema.json) | The root contains `cells`. Code cells use `source` and `execution_count`. An `execute_result` includes its own count, metadata and a MIME bundle in `data`. |
| [Jupyter's notebook format guide](https://nbformat.readthedocs.io/en/latest/format_description.html#code-cell-outputs) | The output guide distinguishes saved results from streams and `display_data`. A MIME bundle can contain both `text/plain` and `text/html`. The [serialization notes](https://nbformat.readthedocs.io/en/latest/format_description.html#top-level-structure) explain how to recombine strings split across a JSON array. |

## Scope of the simulation

The notebooks, readers, shelves and observations are invented. The outer
request groups notebook objects by shelf. That envelope, the per-reader tag
selection, whitespace trimming and the ordered list of run numbers and text
are local assistant conventions. Jupyter defines the representation of cell
tags. The assistant decides how to use them.

Inputs cover selected code and Markdown cells, repeated run numbers, plain
text fragments, HTML-only results and distracting outputs. The fixtures
assume well-formed data and integer result counts. They omit kernel startup,
notebook conversion, rich rendering and validation of arbitrary notebooks.
The reader only inspects saved JSON values. It never evaluates cell source
or renders HTML. No external notebooks, Jupyter package or third-party
programs are used for execution or to generate expected answers.
