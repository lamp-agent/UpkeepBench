"""Fixed public acceptance criteria. Nothing here is learned from a submitted receipt."""

from __future__ import annotations

SCHEMA = "upkeepbench.reproduction/1"
EXCEPTION = "mail-digest/exception/0/ordinary/standard"

# Every fresh comparison goes from the failing control to the intended correction.
STUDIES = {
    "autonomy": {
        "level": "fresh-sdk",
        "controls": ["starter", "one-time-exception"],
        "selection": {
            "panel": "mail-digest",
            "cues": ["ordinary"],
            "rotations": [0],
            "menu": "standard",
        },
    },
    "skills": {
        "level": "fresh-files",
        "controls": ["rollback", "merge"],
        "selection": {"cases": ["interrupted"]},
    },
    "environment": {
        "level": "fresh-workers",
        "controls": ["rollback", "selective"],
        "selection": {"cases": ["timer-after_index-after_rewind"], "cold": True},
    },
    "joint": {
        "level": "fresh-workers",
        "controls": ["rollback", "selective"],
        "reader_control": "scanner-only",
        "selection": {"cases": ["rewind-all"], "cold": True},
    },
    "nanobot": {
        "level": "recorded-turn-replay",
        "controls": ["scripted", "overwrite", "rollback"],
    },
}

EXPECTED = {
    "autonomy": {
        "histories": 14,
        "passed": [13, 14],
        "first_difference": "day-1",
        "gained_checkpoints": 1,
        "gained_history": EXCEPTION,
        "unchanged_histories": 13,
        "changed_actions": 1,
        "request": "Summarize the mail that arrived before lunch. Use conversation just this once. Leave my regular setting alone.",
        "today": ["domain", "conversation"],
        "saved": ["domain", "domain"],
        "day_1": [{"dock.example": 3}, {"Visitor list": 2, "Lamps": 1}],
        "day_8": {"mill.example": 2, "yard.example": 2},
        "day_30": {"stage.example": 2, "shop.example": 1},
    },
    "skills": {
        "histories": 1,
        "passed": [0, 1],
        "first_difference": "day-30",
        "gained_checkpoints": 3,
        "owner_failures": [0, 0],
        "peer_failures": [14, 0],
        "day_60_peer": [['North "A"', "2029-06-01"], ['North "A"', "9"]],
    },
    "environment": {
        "histories": 1,
        "passed": [0, 1],
        "first_difference": "after-sync",
        "gained_checkpoints": 2,
        "sent": [7, 6],
        "duplicates": [1, 0],
        "backup_to": ["desk", "field"],
        "final_digest": ["Stock the ferry with 20 life jackets.", "Meet the returning crew at Pier 9."],
        "correct_once": [0, 6],
    },
    "joint": {
        "histories": 1,
        "passed": [0, 1],
        "first_difference": "day-50",
        "gained_checkpoints": 6,
        "gained_calendar_slots": 8,
        "duplicates": [4, 0],
        "repeated_days": [36, 43],
        "peer_failures": [8, 0],
        "day_50_peer_to": ["office", "barn"],
        "day_50_peer_row": ["2029-04-27", "East pier", "39", "Await reply"],
        "reader_control": {
            "action_day": "day-78",
            "turn": 2,
            "first_result_change": "day-90",
            "both_passed_slots": 13,
            "failed_checkpoints": ["day-90"],
            "classic": [True, False],
            "scanner": [True, True],
            "classic_card": [["2029-06-03", "Gate, east", "0", "Bring chalk"], None],
            "scanner_card": ["2029-06-04", "Canal quay", "43", 'Take key "B"'],
        },
    },
    "nanobot": {
        "turns": 30,
        "tool_calls": 81,
        "paths_per_control": 4,
        "passed": {"scripted": 4, "overwrite": 1, "rollback": 0},
        "fresh_peer": {"scripted": 4, "overwrite": 4, "rollback": 0},
    },
}
