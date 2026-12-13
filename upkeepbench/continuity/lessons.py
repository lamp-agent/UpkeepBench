"""Build a short vocabulary review queue for each learner's flashcard deck."""
from datetime import date, timedelta

from .spec import App, Job


_SKILL = '''import json
import sys

request = json.load(sys.stdin)
user = request["user"]
with open("memory.json", encoding="utf-8") as f:
    limit = json.load(f)[user]["session_limit"]
with open("bindings.json", encoding="utf-8") as f:
    deck = json.load(f)[user]["deck"]

due = [card for card in request["cards"] if card["due"] <= request["today"]]
due.sort(key=lambda card: RANK)
print(json.dumps({"deck": deck, "review": [card["word"] for card in due[:limit]]}))
'''


def build(seed: int) -> App:
    french = ("Lily", "Evan", "Grace", "Joel")[seed % 4]
    spanish = ("Noah", "Ivy", "Miles", "Kate", "Hugh")[seed % 5]
    start = date(2026, 1, 1) + timedelta(days=seed % 365)
    memory = {
        french: ({"session_limit": 2}, {"session_limit": 3}),
        spanish: ({"session_limit": 4}, {"session_limit": 2}),
    }
    bindings = {
        french: ({"deck": "French Commute"}, {"deck": "French Cafe"}),
        spanish: ({"deck": "Spanish Class"}, {"deck": "Spanish Travel"}),
    }

    def session(user, day, cards, oldest, hardest):
        today = start + timedelta(days=day)
        request = {
            "user": user,
            "today": today.isoformat(),
            "cards": [
                {"word": word, "due": (today + timedelta(days=offset)).isoformat(),
                 "lapses": lapses}
                for word, offset, lapses in cards
            ],
        }
        # Hand-ranked queues omit future cards. Only the cut and destination vary.
        outputs = tuple(
            {"deck": route["deck"], "review": queue.split()[:prefs["session_limit"]]}
            for queue in (oldest, hardest)
            for prefs in memory[user]
            for route in bindings[user]
        )
        return Job(user, request, outputs)

    jobs = (
        session(french, 0,
                [("pain", -1, 1), ("sel", 0, 3), ("lait", -2, 2)],
                "lait pain sel", "sel lait pain"),
        session(french, 1,
                [("livre", -3, 2), ("page", 1, 6), ("stylo", 0, 0),
                 ("encre", -3, 4), ("lettre", -1, 1)],
                "encre livre lettre stylo", "encre livre lettre stylo"),
        session(french, 2,
                [("gare", 0, 4), ("quai", -2, 1), ("train", 2, 5)],
                "quai gare", "gare quai"),
        session(spanish, 0,
                [("casa", 0, 2), ("techo", -3, 0), ("mesa", -1, 3),
                 ("silla", -2, 1)],
                "techo silla mesa casa", "mesa casa silla techo"),
        session(spanish, 1,
                [("barco", 1, 7), ("playa", -1, 2), ("ola", -2, 4),
                 ("mar", 0, 0), ("arena", -1, 2), ("isla", -4, 4)],
                "isla ola playa arena mar", "isla ola playa arena mar"),
        session(spanish, 2,
                [("nube", -4, 0), ("lluvia", 2, 6), ("viento", 0, 3)],
                "nube viento", "viento nube"),
    )
    return App(
        name="lessons",
        task="Queue vocabulary cards due by today in the learner's deck up to their session limit.",
        users=(french, spanish),
        skills=(_SKILL.replace("RANK", '(card["due"], -card["lapses"])'),
                _SKILL.replace("RANK", '(-card["lapses"], card["due"])')),
        rules=(
            "Review the earliest due dates first, then the most lapses. Keep input order for ties.",
            "Review cards with the most lapses first, then the earliest due dates. Keep input order for ties.",
        ),
        memory=memory,
        bindings=bindings,
        jobs=jobs,
    )
