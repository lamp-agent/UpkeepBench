# Journal links after the Mistune upgrade

Sources reviewed on 2026-12-13. The workflow targets Mistune 2.0.5 and 3.1.3.

## What changed

Both versions support `create_markdown(renderer="ast")`. The
[2.0.5 guide](https://mistune.lepture.com/en/v2/guide.html#astrenderer)
also shows a dedicated renderer class. The
[official upgrade guide](https://mistune.lepture.com/en/latest/upgrade.html#astrenderer)
documents its removal. The shared string option lets the original job reach
the token reader on both releases. The
[2.0.5 factory](https://raw.githubusercontent.com/lepture/mistune/v2.0.5/mistune/__init__.py)
selects the old AST renderer. The
[3.1.3 factory](https://raw.githubusercontent.com/lepture/mistune/v3.1.3/src/mistune/__init__.py)
uses the parser's token output directly.

The [2.0.5 renderer](https://raw.githubusercontent.com/lepture/mistune/v2.0.5/mistune/renderers.py)
defines the earlier fields. The table links to the corresponding 3.1.3
definitions in the tagged upstream source.

| Information | 2.0.5 token | 3.1.3 token |
| --- | --- | --- |
| Heading depth | `level` | [`attrs.level`](https://raw.githubusercontent.com/lepture/mistune/v3.1.3/src/mistune/block_parser.py) |
| Text and inline code | `text` | [`raw`](https://raw.githubusercontent.com/lepture/mistune/v3.1.3/src/mistune/inline_parser.py) |
| Link destination | `link` | [`attrs.url`](https://raw.githubusercontent.com/lepture/mistune/v3.1.3/src/mistune/helpers.py) on the [link token](https://raw.githubusercontent.com/lepture/mistune/v3.1.3/src/mistune/inline_parser.py) |

The initial job treats an absent heading level as zero. This can silently
empty a reading queue even though parsing succeeded. A second reader uses
only top-level block types for an outline, providing an independent check.

## Fixture boundaries

The journals and user profiles are original synthetic examples. Each request
supplies Markdown strings in memory. The parser uses no plugins. The fixture
covers formatted headings, reference links, repeated destinations and
examples inside quotes or code. The selected journal and section title,
destination filter, first-occurrence rule and outline format are preferences
of this assistant. Expected entries are specified directly with the examples.

The job never renders HTML, retrieves a destination or opens a note path.
Its simple string filter is for organizing the supplied notes. It provides
no validation for file access. The fixture excludes raw HTML, malformed
documents, extension syntax and general Markdown conformance testing.
