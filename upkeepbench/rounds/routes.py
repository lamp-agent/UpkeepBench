"""Coffee stops for Kai's morning walks."""


def editions(s):
    paths = 'dict(nx.shortest_path(graph, weight="minutes"))'
    reader = '''    from inspect import signature
    fields = dict(packet["fields"])
    if "edges" in signature(nx.node_link_graph).parameters:
        fields["edges"] = fields.pop("link")'''
    assert paths in s.repair and reader in s.repair
    quick = s.repair.replace(paths, "dict(nx.all_pairs_shortest_path(graph))")
    other = s.repair.replace(reader, '''    fields = dict(packet["fields"])
    fields["edges"] = fields.pop("link")''')
    return quick, other


TEXT = dict(
    ticket="Plan my coffee stops for both morning walks using the mill map. My two favorites are Briar and Thyme, in that order. Include walking times.",
    owner="Kai",
    title="Map and café choices for my walks",
    request=(
        "Use the mill map and rank Briar ahead of Thyme for these two walks. After that, use "
        "the canal map with Thyme before Briar as usual. Keep Bo's choices as they are.",
        "Use the mill map and rank Briar ahead of Thyme for these two walks. Keep that map and "
        "ranking for all my later walks too. They replace the canal map and my old order of "
        "Thyme before Briar. Keep Bo's choices as they are.",
    ),
    noise=(
        "Sketch from the canal walk",
        "I found my old sketch of the towpath near Thyme. The dotted line was where we stopped to watch the herons. Did anyone get a photo?",
    ),
    item="coffee stop plan",
)
