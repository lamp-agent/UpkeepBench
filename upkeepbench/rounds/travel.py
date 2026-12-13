"""Alternative reader for the travel journal."""


def markdown(s):
    source = s.files["skill.py"]
    for old, new in (
        ('node.get("level", 0)', 'node.get("attrs", node)["level"]'),
        ('node.get("link", "")', 'node["link"] if "link" in node else node["attrs"]["url"]'),
        ('node.get("text", "")', 'node["raw"] if "raw" in node else node["text"]'),
    ):
        assert source.count(old) == 1
        source = source.replace(old, new)
    return source
