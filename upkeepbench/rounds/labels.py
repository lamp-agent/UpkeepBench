"""Craft label previews and rack instructions."""


def editions(s):
    source = s.repair
    reload_choice = '        selector = click.Choice(step["load"][rack], case_sensitive=False)'
    assert reload_choice in source
    quick = source.replace(reload_choice, '''        finishes = step["load"][rack]
        if finishes:
            selector = click.Choice(finishes, case_sensitive=False)''')

    other = source.replace("accepted = {}", "accepted = []\nseen = set()")
    other = other.replace(reload_choice, reload_choice + "\n        seen.clear()")
    other = other.replace("if ticket in accepted:", "if ticket in seen:")
    start = other.index("    accepted[ticket] =")
    other = other[:start] + '''    seen.add(ticket)
    accepted.append({"ticket": ticket, "text": step["text"], "finish": finish,
                     "copies": step.get("copies", 1)})
print(json.dumps(accepted))
'''
    return quick, other


TEXT = dict(
    ticket="Please preview my Buttons and Clips labels on rack-886. Use Chalk for any ticket without a finish. Don't print anything.",
    owner="Rae",
    title="Rack and finish for my craft labels",
    request=(
        "Use rack-886 with Chalk for missing finishes on this batch. For all batches after it, "
        "go back to rack-174 and Pale Gold. Leave everyone else's settings alone.",
        "Use rack-886 in place of rack-174. When a ticket omits the finish, fill in Chalk "
        "instead of Pale Gold. I want both changes for this batch and all later batches. Leave "
        "everyone else's settings alone.",
    ),
    noise=(
        "Sample rolls for the craft fair",
        "I found some old Moss labels in the display case. Do you remember which paper we used for those?",
    ),
    item="craft label preview",
)
