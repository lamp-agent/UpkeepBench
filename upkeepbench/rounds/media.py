"""Alternative implementations for the audio and photo services."""


def plugins(s):
    """Handle unparseable labels where the review list is built."""
    source = s.files["skill.py"]
    header, imports, job = source.partition("import json\nimport sys\n")
    assert "def classify(label):" in header and imports
    old = '''        version = classify(label)
        if version is None:
            review.append(label)
        elif profile["previews"] or not version.is_prerelease:
            if best is None or version > best:
                best, choice = version, label'''
    new = '''        try:
            version = Version(label)
        except InvalidVersion:
            review.append(label)
            continue
        if version.is_prerelease and not profile["previews"]:
            continue
        if best is None or version > best:
            best, choice = version, label'''
    assert job.count(old) == 1
    return imports + "from packaging.version import InvalidVersion, Version\n" + job.replace(old, new)


def albums(s):
    """Let the filesystem bound the traversal and match the suffix literally."""
    source = s.files["skill.py"]
    old = '''pattern = "/**.jpg" if prefs["recursive"] else "/*.jpg"
latest = {}
for path in album.glob(folder + pattern):
    if not album.isfile(path):'''
    new = '''depth = None if prefs["recursive"] else 1
latest = {}
for path in album.find(folder, maxdepth=depth, withdirs=False):
    if not path.endswith(".jpg"):'''
    assert source.count(old) == 1
    return source.replace(old, new)
