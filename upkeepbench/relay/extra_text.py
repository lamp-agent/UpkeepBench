"""Independent, hand-scored changes to document structure and printer layout."""


def journal():
    """Vary block order, nesting and the locations of multiple cues within a block."""
    return [
        (
            {
                "user": "owner",
                "entry": (
                    "[^01]: Ramp bell\n\n"
                    "[^10]: Platform noise\n\n"
                    "## Departure\n\n"
                    "Listen for the wheels[^10], the bell[^01] and the wheels again[^10]."
                ),
            },
            {"tracks": ["01", "10"], "cues": [["10", 2], ["01", 1], ["10", 2]]},
        ),
        (
            {
                "user": "owner",
                "entry": (
                    "Read the sample `[^reed]` silently. Play the wind[^gust].\n\n"
                    "[^reed]: Reed bed\n\n"
                    "[^gust]: Wind on the ridge\n\n"
                    "Cross the stile[^gate] and return to the wind[^gust].\n\n"
                    "[^gate]: Latch\n\n"
                    "[^reed]: Restored reed bed"
                ),
            },
            {"tracks": ["reed", "gust", "gate"], "cues": [["gust", 2], ["gate", 3], ["gust", 2]]},
        ),
        (
            {
                "user": "peer",
                "entry": (
                    "1. Close the shutters[^wood].\n"
                    "2. Open the door[^brass] and ring twice[^bell].\n"
                    "3. Return inside[^brass].\n\n"
                    "[^bell]: Iron bell\n\n"
                    "[^brass]: Handle\n\n"
                    "[^wood]: Shutters"
                ),
            },
            {
                "tracks": ["bell", "brass", "wood"],
                "cues": [["wood", 3], ["brass", 2], ["bell", 1], ["brass", 2]],
            },
        ),
        (
            {
                "user": "peer",
                "entry": (
                    "    [^x]: Sample channel\n"
                    "    Play [^x] before [^air].\n\n"
                    "> Stand still[^air] and face the street[^tram].\n\n"
                    "Walk away[^air].\n\n"
                    "[^tram]: Streetcar\n\n"
                    "[^air]: Room tone"
                ),
            },
            {"tracks": ["tram", "air"], "cues": [["air", 2], ["tram", 1], ["air", 2]]},
        ),
    ]


def width():
    """Mix narrow print heads, four-part titles and joined emoji in compact alternatives."""
    return [
        (
            {
                "user": "owner",
                "cells": 4,
                "strips": [
                    {"seat": "R3", "long": "In\u00adA\u00adB\u00adEnd", "compact": "I"},
                    {"seat": "R2", "long": "West", "compact": "W"},
                    {"seat": "R1", "long": "Lounge", "compact": "👩‍🎤\u00adA"},
                ],
            },
            [
                {"seat": "R3", "lines": ["InA-", "BEnd"]},
                {"seat": "R2", "lines": ["West"]},
                {"seat": "R1", "lines": ["👩‍🎤A "]},
            ],
        ),
        (
            {
                "user": "owner",
                "cells": 3,
                "strips": [{"seat": "D8", "long": "茶\u00ad室A", "compact": "Tea"}],
            },
            [{"seat": "D8", "lines": ["茶-", "室A"]}],
        ),
        (
            {
                "user": "peer",
                "cells": 5,
                "strips": [
                    {"seat": "B9", "long": "👩‍🎤\u00ad👨‍🎤\u00adBox", "compact": "B"},
                    {"seat": "B8", "long": "FrontRow", "compact": "東\u00ad口B"},
                    {"seat": "B7", "long": "North\u00adWest", "compact": "Gallery"},
                ],
            },
            [
                {"seat": "B9", "lines": ["👩‍🎤👨‍🎤-", "Box  "]},
                {"seat": "B8", "lines": ["東口B"]},
                {"seat": "B7", "lines": []},
            ],
        ),
        (
            {
                "user": "peer",
                "cells": 2,
                "strips": [
                    {"seat": "K1", "long": "E\u0301\u00adte", "compact": "E"},
                    {"seat": "K2", "long": "VIP", "compact": "S\u00ad1"},
                    {"seat": "K3", "long": "堂", "compact": "H"},
                ],
            },
            [
                {"seat": "K1", "lines": ["E\u0301-", "te"]},
                {"seat": "K2", "lines": ["S1"]},
                {"seat": "K3", "lines": ["堂"]},
            ],
        ),
    ]
