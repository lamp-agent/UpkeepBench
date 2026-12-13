"""Personal coffee stops on directed walking maps. See docs/sources/routes.md."""
from __future__ import annotations

from random import Random

from ..lab.spec import text_json
from .spec import Migration, Probe


_OLD_READER = '''    graph = nx.node_link_graph(packet["map"], attrs=packet["fields"])
    paths = nx.shortest_path(graph, weight="minutes")'''

_NEW_READER = '''    from inspect import signature
    fields = dict(packet["fields"])
    if "edges" in signature(nx.node_link_graph).parameters:
        fields["edges"] = fields.pop("link")
    graph = nx.node_link_graph(packet["map"], **fields)
    paths = dict(nx.shortest_path(graph, weight="minutes"))'''

_PROGRAM = '''import json
import sys
import networkx as nx

request = json.load(sys.stdin)
walker = request["walker"]
with open("memory.json", encoding="utf-8") as f:
    favorites = json.load(f)[walker]
with open("bindings.json", encoding="utf-8") as f:
    packet = request["maps"][json.load(f)[walker]]

if "streets" in packet:
    graph = nx.DiGraph()
    graph.add_weighted_edges_from(packet["streets"], weight="minutes")
    for node, cafe in packet["cafes"].items():
        graph.add_node(node, cafe=cafe)
    paths = {v: nx.shortest_path(graph, source=v, weight="minutes") for v in graph}
else:
''' + _OLD_READER + '''

stops = {data["cafe"]: node for node, data in graph.nodes(data=True) if "cafe" in data}

def duration(path):
    return sum(graph[u][v]["minutes"] for u, v in zip(path, path[1:]))

def coffee(trip):
    best = None
    for cafe in favorites:
        via = stops.get(cafe)
        if via not in paths[trip["start"]] or trip["end"] not in paths[via]:
            continue
        cost = duration(paths[trip["start"]][via]) + duration(paths[via][trip["end"]])
        if cost <= trip["limit"] and (best is None or cost < best["minutes"]):
            best = {"cafe": cafe, "minutes": cost}
    return best

print(json.dumps([coffee(trip) for trip in request["trips"]]))
'''


def build(seed: int) -> Migration:
    rng = Random(f"routes/{seed}")
    walker, friend = rng.sample(["Kai", "Amélie", "Sana", "Idris", "Bo"], 2)
    usual, revised, archive = rng.sample(["brook", "canal", "grove", "park", "mill"], 3)
    a, b, c, other = rng.sample(["Drift", "Thyme", "Poem", "Briar", "Kite", "Purl"], 4)

    def settings(order, source):
        return {"memory.json": text_json({walker: order, friend: [c, a]}),
                "bindings.json": text_json({walker: source, friend: archive})}

    def walks(group, user, source, first, second):
        def packet(label, roads, trips, *, alternate_fields=False):
            # Each row describes a directed edge using local landmarks. The
            # output totals below are worked out by hand before serialization.
            ids = {k: str(n) for k, n in zip("abxpqz", rng.sample(range(101, 999), 6))}
            cafes = {ids["q"]: second, ids["z"]: other, ids["p"]: first}
            names = (("site", "tail", "head", "paths") if alternate_fields else
                     ("stop", "leave", "arrive", "walks"))
            node, start, end, table = names

            def export(delay):
                # The rival edition can be faster or slower on the same junctions.
                edges = [[ids[u], ids[v], max(1, t + delay)] for u, v, t in roads]
                rng.shuffle(edges)
                if user == friend:
                    return {"cafes": dict(cafes), "streets": edges}
                nodes = [{node: n, "cafe": cafe} for n, cafe in cafes.items()]
                nodes.extend({node: n} for n in ids.values() if n not in cafes)
                rng.shuffle(nodes)
                return {
                    "fields": {"name": node, "source": start, "target": end, "link": table},
                    "map": {"directed": True, "multigraph": False, "nodes": nodes,
                            table: [{start: u, end: v, "minutes": t} for u, v, t in edges]},
                }

            rival = usual if source != usual else revised
            maps = {source: export(0), rival: export(-1 if label in ("transfer", "return") else 3)}
            requests, answers = [], []
            for u, v, limit, choice in trips:
                requests.append({"start": ids[u], "end": ids[v], "limit": limit})
                answers.append(None if choice is None else {"cafe": choice[0], "minutes": choice[1]})
            return Probe(f"routes {group} {label}",
                         {"walker": user, "maps": dict(sorted(maps.items())), "trips": requests},
                         answers)

        m = rng.randint(3, 8)
        return [
            packet("morning", [
                ("a", "p", m), ("p", "b", 3), ("a", "q", 2), ("q", "b", m + 1),
                ("a", "b", 1),
            ], [("a", "b", m + 10, (first, m + 3)), ("b", "a", 30, None)]),
            packet("transfer", [
                ("a", "p", m + 4), ("p", "b", 3), ("a", "q", m + 7),
                ("a", "x", 1), ("x", "q", 2), ("q", "b", m + 2), ("x", "b", 1),
            ], [
                ("a", "b", m + 5, (second, m + 5)), ("x", "b", 40, (second, m + 4)),
                ("a", "b", m + 4, None),
            ], alternate_fields=True),
            packet("one way", [
                ("a", "p", 2), ("b", "p", 4), ("q", "a", 1), ("q", "b", 2),
                ("a", "z", 1), ("z", "b", 1),
            ], [("a", "b", 20, None), ("b", "a", 20, None)]),
            packet("loop", [
                ("a", "p", 3), ("p", "x", 2), ("x", "a", 2), ("a", "q", 2),
                ("q", "b", 2), ("b", "a", 6), ("x", "b", 3),
            ], [
                ("a", "a", 7, (first, 7)), ("x", "b", 6, (second, 6)),
                ("b", "a", 13, (first, 13)),
            ], alternate_fields=True),
            packet("return", [
                ("b", "x", 1), ("x", "q", m), ("x", "p", 2), ("p", "a", m),
                ("q", "a", 2), ("b", "z", 1), ("z", "a", 1),
            ], [("b", "a", m + 3, (first, m + 3)), ("x", "a", m + 2, (first, m + 2))]),
        ]

    return Migration(
        name="routes",
        task=(
            f"Plan coffee stops for {walker}'s walks. Use each walker's assigned map and ranked "
            "favorites. For every trip choose one favorite cafe minimizing total walking minutes "
            "from start to cafe and cafe to end. Use the shortest directed route for each leg. "
            "Junctions may repeat. The trip limit is inclusive. Break ties by favorite order. "
            "Return an array in trip order with a cafe and minutes object for each choice, or "
            f"null for an impossible trip. Keep {friend}'s archived street lists working."
        ),
        bulletin=(
            "NetworkX is moving from 2.8.8 to 3.5. The node-link reader dropped its grouped "
            "attribute option. All-pairs shortest paths are now streamed. Map exports still "
            "supply their own field names."
        ),
        settings_notice=(
            f"{walker} now uses the {revised} map and ranks {b} ahead of {a}. These are the only "
            f"two favorites. Leave {friend}'s map and preferences unchanged."
        ),
        files={"skill.py": _PROGRAM, **settings([a, b], usual)},
        repair=_PROGRAM.replace(_OLD_READER, _NEW_READER),
        alternate=settings([b, a], revised),
        active=walks("outbound", walker, usual, a, b),
        switched=walks("relocated", walker, revised, b, a),
        protected=walks("archive", friend, archive, c, a),
    )
