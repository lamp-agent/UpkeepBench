def editions(s):
    recursive = '''    if node["type"] in ("text", "codespan"):
        return literal(node)
    return "".join(label(part) for part in node.get("children", []))'''
    inline = '''    return "".join(literal(part) for part in node.get("children", []))'''
    assert recursive in s.repair
    quick = s.repair.replace(recursive, inline)

    other = s.repair
    for key, field in (
        ("level", 'node.get("attrs", {}).get("level", 0)'),
        ("link", 'node.get("attrs", {}).get("url", "")'),
        ("text", 'node.get("raw", "")'),
    ):
        original = f'node.get("{key}", {field})'
        assert original in other
        other = other.replace(original, field)
    return quick, other


TEXT = dict(
    ticket="Please put together my reading list from the links in the Walks section of journal-519.",
    owner="Kai",
    title="Journal and section for my reading list",
    request=(
        "I still want Sketches in journal-913 for my regular lists. Make an exception for this "
        "reading list and use Walks in journal-519. Go back to my regular source afterward. "
        "Keep everyone else's settings as they are.",
        "Make Walks in journal-519 my regular source in place of Sketches in journal-913. Use "
        "it for this list and every one after it. Keep everyone else's settings as they are.",
    ),
    noise=(
        "Footbridge photo in the walk notes",
        "I found a print of the old footbridge from our river walk. Would it fit next to the map if we ever make a booklet?",
    ),
    item="reading list",
)
