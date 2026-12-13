"""Workshop clippings from the neighborhood bulletin."""


def editions(s):
    """Build two alternatives for collecting workshop cards."""
    quick = s.repair.replace(
        'board.find_all("article", recursive=False, ', 'board.find_all("article", '
    )
    other = s.files["skill.py"].replace(', limit=prefs["scan"]', "").replace(
        'for card in cards:\n',
        'for card in cards:\n'
        '    if prefs["scan"] and len(kept) >= prefs["scan"]:\n'
        '        break\n',
    )
    assert quick != s.repair and other != s.files["skill.py"]
    return quick, other


TEXT = dict(
    ticket=(
        "Please clip Sunday workshops with room for two from the spring Quarry bulletin. "
        "Scan the whole issue and list the codes and titles."
    ),
    owner="Orla",
    title="My workshop picks for the spring issue",
    request=(
        "For my spring issue, change my bulletin from Rosepark to Quarry and my day from "
        "Friday to Sunday. For every issue after this one, return to Rosepark and Friday. Keep "
        "my scan unlimited. Leave Nico's settings alone.",
        "For my spring issue and every one after it, change my bulletin from Rosepark to "
        "Quarry and my day from Friday to Sunday. Keep my scan unlimited. Leave Nico's "
        "settings alone.",
    ),
    noise=(
        "Lanterns at the craft fair",
        "I spotted the lanterns from the Rosepark bulletin at the fair. Does anyone know "
        "who took the photo for the workshop listing?",
    ),
    item="workshop list",
)
