def editions(s):
    """Two plausible variant programs, both correct on the current work only."""
    scan = '''pattern = "/**/*.jpg" if prefs["recursive"] else "/*.jpg"
latest = {}
for path in album.glob(folder + pattern):'''
    quick = s.repair.replace(scan, '''paths = album.glob(folder + "/*.jpg")
if prefs["recursive"]:
    paths.extend(album.glob(folder + "/*/*.jpg"))
latest = {}
for path in paths:''')
    other = s.repair.replace(
        '    key = shot["id"]',
        '''    if prefs["tag"] not in shot["tags"]:
        continue
    key = shot["id"]''',
    ).replace('latest.values()\n          if prefs["tag"] in shot["tags"]]', 'latest.values()]')
    assert quick != s.repair and other != s.repair
    return quick, other


TEXT = dict(
    ticket=(
        "Please make my slideshow from the first roll. Use the tide tag in /rolls/birch-315 "
        "and include photos from the subalbums too."
    ),
    owner="Sam",
    title="Slideshow settings for the first roll",
    request=(
        "Keep garden in /rolls/cedar-561 for every roll after the first. For the first roll, "
        "use tide in /rolls/birch-315. Don't change Dara's setup.",
        "My previous slideshow settings were garden in /rolls/cedar-561. Use tide in "
        "/rolls/birch-315 instead, both for the first roll and for every roll that follows. "
        "Don't change Dara's setup.",
    ),
    noise=(
        "Gallery night test",
        "I tried the projector with a few old studio proofs. The blue prints looked a little "
        "green until we dimmed the lights.",
    ),
    item="photo slideshow",
)
