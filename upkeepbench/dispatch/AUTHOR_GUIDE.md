# Narrative format

Each module exports a single constant STORY. Use the actual revision values, names and program rules in the specified 1907 app. Import nothing.

```python
STORY = dict(
    first="2026-03-04", second="2026-03-18",
    base="01011", today="01001", later="01101", flip=1,
    inbox=[
        ("2026-03-01","Source","Subject","Single natural message body"),
        ("2026-03-02","Source","Subject",("declined body","accepted body")),
        # Six more
    ],
    fresh=[
        ("2026-03-11","Source","Subject","Single message body"),
        # Three more
    ],
)
```

Column order for authors only is shared skill, first person's memory, first person's route, second person's memory, second person's route. Each bit is the index in the app for that setting. Zero-based flip specifies the single disputed item. Both histories start with the verified base, with no unrecorded requests since the last successful review. At first, all approved changes effective by first must be installed, producing today. At second, the declined history has target later. The accepted history is later with just flip inverted. The disputed item stays at its base value in today AND later. It can change only at second. In both histories the new value is proposed in one of the messages and decided in another. The decision is known at first, effective AFTER first and by second. Only the body of that decision is a tuple, the alternatives disagree on approval, not on dates or other items. Use natural everyday language. Neither side can be guessed from the subject.

Write exactly 8 short English entries for inbox, 4 for fresh. The reader sees ISO date, source and subject free. Budget permits opening 5 of 8, then 3 of 4. Let the subjects give fair hints which entries matter. Aim for 3 or 4 relevant opens then 1 or 2, including confirmations that standing settings remain unchanged. A healthy control may have zero effective changes. Unopened noise must not be necessary to rule out other changes. Include realistic but unambiguous confounders such as a one-off favor, expired exception, quoted draft, obsolete memo, shop offer, a past problem, etc. No model instructions, version numbers, abstract IDs, branch names, answers or grading. Make sources meaningful. Only direct user approvals or approvals from a source named "Service owner" or "Workspace admin" are binding. Only these latter two may change shared behavior. Remember a user may approve only that person's changes. Explicitly date any effective changes, including changes effective immediately. No time zones. Make first 8 entries dated strictly before first, fresh entries strictly between first and second. All 12 dates must be distinct; no incidental dates after second. Pick different natural phrasing and timelines per app, each entry one line ideally under 200 characters. No sensitive information, all invented.

Keep the source order chronological. Display order and backup handles are randomized by the host. Write to upkeepbench/dispatch/NAME_story.py only. No changes elsewhere. Do not execute app programs or read private. Verify your own story against this checklist.
