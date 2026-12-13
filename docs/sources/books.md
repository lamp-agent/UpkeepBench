# Books · personal reading lists

Sources checked on 2026-12-13.

## Navigation formats

- [IDPF Open Packaging Format 2.0.1, §2.4.1](https://idpf.org/epub/20/spec/OPF_2.0_latest.htm)
  (2010-09-04) requires the NCX for EPUB 2. The fixture reads the nested
  `navPoint` elements in `navMap`, their `navLabel/text` and the `src` of
  `content`. [DAISY Z39.86-2005, §8](https://www.daisy.org/z3986/2005/Z3986-2005.html)
  defines the NCX vocabulary and namespace.
- [EPUB 3 Overview, §1.2.2](https://www.w3.org/publishing/epub32/epub-overview.html)
  (2019-05-08) describes the transition from NCX to XHTML navigation.
- [W3C EPUB 3.3, §7 and appendix C.2](https://www.w3.org/TR/2026/REC-epub-33-20260113/)
  (2026-01-13) defines a single table of contents marked by `toc` in
  `epub:type` and allows a separate `page-list`. The attribute belongs to
  `http://www.idpf.org/2007/ops`. In the XHTML lists, an `a` gives a label
  and `href`, a `span` groups entries, and nested `ol` elements add depth.

## Fixture scope

The JSON request supplies one extracted XML string in `navigation`. NCX
samples omit publication metadata. Labels use text and occasional emphasis.
The exercise skips archive handling, package discovery, validation, media
alternatives and URL resolution.

The reading app supplies `reader` and a per-device `finished` map. It compares
complete targets including fragments, folds title whitespace and limits each
reader's unread list in document order. These are local app choices. The two
readers, devices, titles, histories, links and programs are synthetic.
