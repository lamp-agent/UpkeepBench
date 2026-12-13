# Plugins · audio plug-in shortlist

Sources checked on 2026-12-13.

## Change in packaging

The [PyPA changelog](https://packaging.pypa.io/en/stable/changelog.html)
dates packaging 21.3 to 2021-11-17, the removal of `LegacyVersion` in 22.0
to 2022-12-07, and 24.2 to 2024-11-08. The
[21.3 parser](https://github.com/pypa/packaging/blob/21.3/packaging/version.py)
falls back to a legacy object when strict parsing fails. The
[24.2 parser](https://github.com/pypa/packaging/blob/24.2/src/packaging/version.py)
propagates `InvalidVersion`. Both releases provide the strict `Version`
constructor and the `is_prerelease` property.

The [version API](https://packaging.pypa.io/en/stable/version.html) and
[PyPA version specification](https://packaging.python.org/en/latest/specifications/version-specifiers/)
describe comparisons, normalization, release phases, epochs and local labels.
The hand-selected examples exercise numeric ordering, equivalent spellings,
implicit post-releases and the distinction between preview and final builds.

## Local workflow

Two fictional music producers have separate favorites, preview preferences
and catalog mappings. The catalogs are synthetic JSON snapshots. The job
compares labels only within a favorite and an exact audio format. Keeping
the first spelling of equivalent versions and reporting unknown labels for
review are application choices. No real plug-in compatibility is inferred.

The two main profiles see identical requests. Only their preferences and
catalog selection change. Expected choices and review positions are authored
independently of the parser. The job performs no downloads, installation,
plug-in loading or directory scans.
