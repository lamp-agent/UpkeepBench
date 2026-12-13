# Albums · a personal photo slideshow

Sources checked on 2026-12-13. This scenario compares two pinned releases of
fsspec using the same photo metadata and folder layout.

## Library behavior

The [fsspec API reference](https://filesystem-spec.readthedocs.io/en/latest/api.html#fsspec.implementations.memory.MemoryFileSystem)
describes the in-memory filesystem. The tagged implementations for
[2023.9.2](https://github.com/fsspec/filesystem_spec/blob/2023.9.2/fsspec/implementations/memory.py#L15-L41)
and [2025.3.2](https://github.com/fsspec/filesystem_spec/blob/2025.3.2/fsspec/implementations/memory.py#L16-L41)
inherit glob matching from the base filesystem. A fresh process handles each
request, so the shared in-process store does not carry photos between jobs.

- The [2023.9.2 glob implementation](https://github.com/fsspec/filesystem_spec/blob/2023.9.2/fsspec/spec.py#L546-L582)
  expands double stars with regular expressions. A pattern ending in
  `/**.jpg` matches files at the album root and in subfolders.
- In [2025.3.2 the matcher](https://github.com/fsspec/filesystem_spec/blob/2025.3.2/fsspec/spec.py#L550-L569)
  calls [glob_translate](https://github.com/fsspec/filesystem_spec/blob/2025.3.2/fsspec/utils.py#L656-L691).
  The translator raises `ValueError` when `**` shares a path component with
  other characters. A standalone `**` followed by a separate `*.jpg` component
  covers zero or more subfolders. A single `*.jpg` component keeps the studio
  export limited to direct children.

## Local choices and limits

The people, albums, tags and filenames are invented. Each entry in `files`
contains a metadata record in place of image bytes. The exercise covers
file selection and slideshow ordering. It omits image decoding, metadata
extraction, disk scans and remote storage.

The two personal profiles see identical exports. The assigned root and
favorite tag change together. File scope and the exact lowercase extension
are checked before comparing revisions. A retagged edit can remove a photo
from the slideshow. Equal revisions use the first path in lexical order.
The photographer's independent studio selection stays nonrecursive.

The generator assigns expected photo IDs directly to each batch. Cases
include an album directory whose name ends in `.jpg`, nested edits, repeated
IDs across roots, same-day captures and a selection with no matching photos.
