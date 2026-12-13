# Clipping workshops from a saved bulletin

Sources reviewed on 2026-12-13. The two environments use [Beautiful Soup 4.12.3](https://pypi.org/project/beautifulsoup4/4.12.3/) (2024-01-17) and [Beautiful Soup 4.13.4](https://pypi.org/project/beautifulsoup4/4.13.4/) (2025-04-15).

## A silent change in filtered searches

The [maintainer's 4.13 beta notes](https://groups.google.com/g/beautifulsoup/c/cX5m7s8v9TM) describe a change from unlimited matching to zero matches for `limit=0`. The [4.13 release announcement](https://groups.google.com/g/beautifulsoup/c/GHpJYIlF6AA) describes the filtering changes more broadly. The [search guide](https://www.crummy.com/software/BeautifulSoup/bs4/doc/#the-limit-argument) explains ordinary positive limits and how to restrict a search to direct children.

The pinned releases give a more specific result. In an isolated comparison, a parent had two matching direct `article` children. The search used `find_all` with an attribute filter, `recursive=False` and `limit=0`.

| Release | Matches returned |
| --- | --- |
| 4.12.3 | Both articles |
| 4.13.4 | Only the first article |

The job can therefore produce a plausible partial list without an exception. This observation applies to the filtered search exercised here. A search by tag name alone can use another execution path. The expected lists follow the household's saved preferences independently of either release.

## Fixture boundaries

Both profiles receive the same pair of invented HTML bulletins, party size and reader identity. The reader can change the assigned bulletin and preferred weekday independently. The household uses zero for a full scan. Another reader inspects only the first two open listings on the selected day, including those with too few seats. That cap applies before checking seats or merging repeated class codes.

The skill uses Python's built-in HTML parser through Beautiful Soup. The saved pages contain inline headings, character references, repeated codes, closed classes and nested promotions. Each issue supplies its own expected codes and plain titles. No live sites, browser, external files or network requests are part of the job.
