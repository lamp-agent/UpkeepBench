# Reading queue and JSON Feed

Official documentation checked on 2026-12-13.

The [version 1 specification](https://www.jsonfeed.org/version/1/) describes a singular
optional `author` object. An item can supply its own credit or inherit the feed's.
The [1.1 announcement](https://www.jsonfeed.org/2020/08/07/json-feed-version.html)
on 2020-08-07 introduced support for multiple authors. The
[version 1.1 specification](https://www.jsonfeed.org/version/1.1/) covers item
inheritance and the transition under *Items* and *Deprecations*. At either
level a reader favors `authors` over a coexisting `author`. A singular credit
remains valid. A contributor can have a name without a URL.

The fixture uses private, synthetic feed snapshots. Each contains `version`,
`title` and `items`. Items have string IDs and original `content_text`.
Each item with any credit uses its own byline. Only items without credits
inherit the feed byline. The examples include coauthors, legacy objects,
different credits in compatibility fields and updates sharing a prior item ID.

The surrounding reader, feed aliases, subscription preferences and per-source
read history are local application choices. A subscription matches an exact
author URL and returns unread IDs in feed order. These rules are independent
of the format. No remote feeds are fetched. Discovery, pagination, URL
normalization and article rendering are outside this exercise.
