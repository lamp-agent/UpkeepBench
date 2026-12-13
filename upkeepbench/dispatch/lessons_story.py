STORY = dict(
    first="2026-04-10", second="2026-04-24",
    base="00110", today="00110", later="10111", flip=1,
    inbox=[
        ("2026-04-01", "Service owner", "Review settings checked", "Earliest due first, then most lapses, with ties kept in input order. Both get two cards per session. Joel uses French Cafe and Miles uses Spanish Class. No requests since the check."),
        ("2026-04-02", "Language club", "Spare conversation tables", "We have a few seats left at the French table for anyone who wants to practice ordering lunch."),
        ("2026-04-03", "French tutor", "An extra card for Joel?", "Joel, how about going from two cards to three per session on April 14? That would give us room for one more verb."),
        ("2026-04-04", "Joel", "Re: An extra card for Joel?", (
            "Two still fits my coffee break best. Please skip the April 14 increase and keep my limit at two cards per session.",
            "I can spare another minute. Please raise my limit to three cards per session starting April 14.",
        )),
        ("2026-04-05", "Miles", "Paper copy for the train", "Could you print the station names from Spanish Travel for my ride home today? I just need the one sheet."),
        ("2026-04-06", "Bookshop", "Pocket dictionaries on sale", "Show your club card at the counter for a discount on the new pocket dictionaries."),
        ("2026-04-07", "Miles", "My deck after the last class", "My course wraps up next week. Switch my regular deck from Spanish Class to Spanish Travel starting April 17."),
        ("2026-04-09", "French tutor", "Yesterday's pronunciation drill", "We borrowed a few phrases from French Commute for the group warmup. Everyone got the station names right."),
    ],
    fresh=[
        ("2026-04-11", "Joel", "Found my notebook", "The blue notebook turned up in my coat pocket. Thanks for looking in the classroom."),
        ("2026-04-15", "Service owner", "New review order for everyone", "Starting April 16, show cards with the most lapses first. For equal lapse counts, take the earliest due dates first. Keep input order for any remaining ties."),
        ("2026-04-18", "Spanish tutor", "Old class handouts", "The spare Spanish Class worksheets are in the hall cupboard if anyone wants a paper copy."),
        ("2026-04-22", "Language club", "Friday room booking", "We're using the upstairs room for conversation practice this week. The usual room is being painted."),
    ],
)
