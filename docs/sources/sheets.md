# Sewing supplies from a pattern workbook

Sources checked on 2026-12-13. The runtime pair is [openpyxl 3.0.10](https://pypi.org/project/openpyxl/3.0.10/) (2022-05-19) and [openpyxl 3.1.5](https://pypi.org/project/openpyxl/3.1.5/) (2024-06-28). Both use [et_xmlfile 2.0.0](https://pypi.org/project/et-xmlfile/2.0.0/). The project's stable API documentation identifies itself as 3.1.3.

## Why an upgrade can change an order

The [3.0.10 guide](https://openpyxl.readthedocs.io/en/3.0/defined_names.html) and [lookup implementation](https://openpyxl.readthedocs.io/en/3.0/_modules/openpyxl/workbook/defined_name.html#DefinedNameList.get) show that the workbook's name lookup accepts a sheet index as its second argument. A missing local name permits the assistant to try the workbook default.

The [3.1 release notes](https://openpyxl.readthedocs.io/en/stable/changes.html) record changes to defined names. The [3.1 guide](https://openpyxl.readthedocs.io/en/stable/defined_names.html) and [workbook reader](https://openpyxl.readthedocs.io/en/stable/_modules/openpyxl/reader/workbook.html#WorkbookParser.assign_names) describe how the library assigns local definitions to individual worksheets. The workbook collection is a [dictionary subclass](https://openpyxl.readthedocs.io/en/stable/_modules/openpyxl/workbook/defined_name.html#DefinedNameDict). Its second lookup argument serves as a default value. A global name matching a local one can therefore return a plausible but incorrect range without raising an exception.

## Fixture boundaries

The builder creates original, synthetic workbooks in memory with Python's standard ZIP and XML utilities. The package follows Microsoft's [SpreadsheetML structure guide](https://learn.microsoft.com/en-us/office/open-xml/spreadsheet/structure-of-a-spreadsheetml-document). Each request transports one workbook as base64 with a maker and counts of materials already on hand. The skill loads the workbook through openpyxl.

The two tabs use static two-column ranges with text and integer cells. Their order can change. A local definition can span both tabs, and the same item can appear in several areas. A second maker uses the global list even when local alternatives exist. Kit counts, tab choices, names, inventory and the rule for combining shortages are invented. The fixture builder supplies expected quantities by arithmetic independent of openpyxl. It omits styling, formula evaluation, dynamic names, external references and disk-based workbook access.
