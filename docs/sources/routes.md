# Routes · coffee stops on a walk

Sources checked on 2026-12-13. The maps and personal preferences are original
synthetic data. Both installations read the same map formats.

## NetworkX behavior

| Operation | NetworkX 2.8.8 | NetworkX 3.5 |
| --- | --- | --- |
| Read a node-link map | The [2.8.8 reader](https://networkx.org/documentation/networkx-2.8.8/reference/readwrite/generated/networkx.readwrite.json_graph.node_link_graph.html) accepts a deprecated `attrs` dictionary mapping internal names to export fields. | The [3.2 release notes](https://networkx.org/documentation/networkx-3.2/release/release_3.2.html#api-changes) record its removal. The [3.5 reader](https://networkx.org/documentation/networkx-3.5/_modules/networkx/readwrite/json_graph/node_link.html#node_link_graph) takes separate fields. For the edge list it supports `edges` and the deprecated `link` spelling. |
| Find paths with both endpoints omitted | The [2.8.8 path API](https://networkx.org/documentation/networkx-2.8.8/reference/algorithms/generated/networkx.algorithms.shortest_paths.generic.shortest_path.html) returns a nested dictionary indexed by origin and destination. | The [3.5 implementation](https://github.com/networkx/networkx/blob/networkx-3.5/networkx/algorithms/shortest_paths/generic.py#L40-L164) returns an iterator over origins and their destination tables. Specifying only the origin still returns a destination table. |

The initial city reader uses both older behaviors. Updating only the map
parser leaves a second failure when a trip looks up two legs. A friend's
archived walks use edge triples and single-origin lookups, exercising a
separate working path in the same program.

## Local rules and limits

Each map is a small directed graph with unique junction IDs, one edge at most
per ordered pair and positive whole-minute costs. City exports supply their
field names. Different editions cover the same junctions and can be faster
or slower. The selected map applies to the whole batch.

The walker wants one stop at a favorite cafe. Each leg uses minimum walking
time. A junction may recur on the way back. The limit includes both legs
and excludes time spent inside. The walker breaks equal-time ties by personal
rank. The profile change reverses that order and selects a different map.
Expected cafe names and totals are specified directly from the constructed
legs. The fixture checks totals without requiring a particular path through
equally fast junctions.

Street names, geographic coordinates, opening hours and live routing services
are outside the exercise. No additional numerical package is required.
