STORY = dict(
    first="2026-01-28", second="2026-02-14",
    base="00110", today="01110", later="11010", flip=4,
    inbox=[
        ("2026-01-08", "Circulation desk", "Last month's late notice", "We traced the late notice to a book left in the overnight bin. Your return was on time."),
        ("2026-01-11", "Tess", "More time to get to the library", "One day is too short for me. Starting January 15, please remind me three days before each book is due."),
        ("2026-01-13", "Reading group", "A lift this Saturday", "I can take your books back on my way to the meeting this Saturday. Just this once, as I'll be on foot next week."),
        ("2026-01-16", "Calendar support", "Calendar proposal for Graham", "Could we move Graham's loan reminders from Graham/Books to Graham/Personal starting February 5?"),
        ("2026-01-18", "Friends of the library", "Used book sale", "The sale tables are up in the lobby. All the paperbacks on the blue cart are half price."),
        ("2026-01-21", "Graham", "My decision on the calendar move", (
            "I've checked both calendars. Please skip the move proposed for February 5 and leave my loan reminders where they are.",
            "I've checked both calendars. Please go ahead with the proposed move for my loan reminders on February 5.",
        )),
        ("2026-01-24", "Children's desk", "Old renewal leaflet", "Some old leaflets say a book can be renewed twice. We pulled those copies from the rack last week."),
        ("2026-01-26", "Tess", "Found my library card", "It was tucked inside the atlas. No need for that replacement card after all."),
    ],
    fresh=[
        ("2026-01-30", "Graham", "A reminder I copied by hand", "I put a second reminder for the atlas on a sticky note. That's just for this one book."),
        ("2026-02-02", "Service owner", "New renewal policy for all readers", "From February 6, renew only unfinished books with no holds and at most one prior renewal. Return all others."),
        ("2026-02-07", "Bookshop", "Desk calendars on sale", "We've marked down our remaining desk calendars. Pick one up at the counter while supplies last."),
        ("2026-02-11", "Tess", "Where to put my due dates", "Starting February 12, use Tess/Home for all my loan reminders. I'm retiring Tess/Errands."),
    ],
)
