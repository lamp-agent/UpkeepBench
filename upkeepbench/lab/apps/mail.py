"""Offline mail jobs on MIME messages, conversation exports and invitation feeds.

Siblings share a task, symptom and failure output, not identical records. The
seed and sibling vary names, role assignments, dates and IDs to limit copying
answers between siblings. Those differences can also affect difficulty. The
event logs are synthetic observations, not measurements of real services.
"""
from __future__ import annotations

from datetime import date, timedelta
from email.message import EmailMessage
from email.policy import SMTP
import random

from ..spec import Check, Episode, LAYERS, VARIANTS, text_json


_BOOT = '''import json
import sys

with open("memory.json", encoding="utf-8") as source:
    memory = json.load(source)
with open("bindings.json", encoding="utf-8") as source:
    bindings = json.load(source)
request = json.load(sys.stdin)
'''


def _episode(family, variant, task, symptom, memory, skill, bindings, previous,
             alternative, mapping, coupled, policy, protocol, incident, checks):
    current = dict(zip(LAYERS, (text_json(memory), skill, text_json(bindings))))
    other = dict(zip(LAYERS, (text_json(previous), alternative, text_json(mapping))))
    edits = {
        "memory": LAYERS[:1],
        "skill": LAYERS[1:2],
        "binding": LAYERS[2:],
        "coupled": coupled,
        "transient": (),
        "healthy": (),
    }[variant]
    files = {**current, **{name: other[name] for name in edits},
             "policy.txt": policy, "protocol.txt": protocol, "service.log": incident}
    reference = {name: current[name] for name in edits}
    observation = "The latest delivery matched the usual schedule." if variant == "healthy" else symptom
    return Episode(family, variant, task, observation, files, reference, checks)


def _context(family, variant, seed):
    rng = random.Random(f"{family}/{seed}/{variant}")
    team, peer = rng.sample(["cedar", "maple", "willow", "pine", "ash"], 2)
    today = date(2026, 5, 10) + timedelta(days=rng.randrange(140))
    return team, peer, today, rng


def _pair(rng, first, second):
    return (first, second) if rng.getrandbits(1) else (second, first)


def _log(day, variant, service, event):
    history = f"{day - timedelta(days=3)} 11:00 UTC {service} maintenance complete. Queue drained.\n"
    if variant == "transient":
        return history + (
            f"{day} 08:57 UTC {service} paused. {event}\n"
            f"{day} 09:04 UTC {service} resumed. Affected data is available for replay.\n"
        )
    return history + f"{day} 08:55-09:05 UTC {service} online. No dropped records or delays.\n"


_DISPATCH = _BOOT + '''
from email import policy
from email.parser import Parser
from email.utils import parseaddr

def address(header):
    return parseaddr(str(header))[1].lower()

parser = Parser(policy=policy.default)
seen = set()
jobs = []
for raw in request["messages"]:
    mail = parser.parsestr(raw)
    mid = str(mail["Message-ID"])
    desk = memory["vendors"].get(address(mail["From"]))
    recipient = address(mail.get("Delivered-To") or mail["To"])
    if not desk or recipient != bindings["intake"][desk] or mid in seen:
        continue
    pdfs = [part.get_filename() for part in mail.iter_attachments()
            if part.get_content_type() == "application/pdf"
            and part.get_content_disposition() == "attachment" and part.get_filename()]
    if pdfs:
        seen.add(mid)
        jobs.append({"message": mid, "desk": desk, "attachments": pdfs})
print(json.dumps(jobs))
'''


def _dispatch(seed, variant):
    family = "mail_invoice_dispatch"
    team, peer, day, rng = _context(family, variant, seed)
    tag = str(rng.randrange(1000, 9999))
    vendor, partner, resident = [f"ap@{name}{tag}.example" for name in ("dune", "ruby", "birch")]
    inbox, retired = _pair(rng, f"{team}+bills{tag}@intake.example", f"{team}{tag}@intake.example")
    neighbor = f"{peer}+ap{tag}@intake.example"
    vendors = {vendor: team, partner: team, resident: peer}
    memory = {"vendors": vendors}
    previous = {"vendors": {**vendors, vendor: peer}}
    bindings = {"intake": {team: inbox, peer: neighbor}}
    mapping = {"intake": {team: retired, peer: neighbor}}
    destination, intermediate = _pair(rng, "Delivered-To", "X-Original-To")
    skill = _DISPATCH.replace("Delivered-To", destination)
    alternative = _DISPATCH.replace("Delivered-To", intermediate)

    def mid(n):
        return f"<bill-{tag}-{n}@letters.example>"

    def mail(n, sender, visible, delivered=None, files=()):
        item = EmailMessage(policy=SMTP)
        item["Message-ID"] = mid(n)
        item["From"] = f"Accounts Payable <{sender}>"
        item["To"] = visible
        if delivered:
            item[destination] = delivered
            item[intermediate] = visible
        item["Subject"] = f"Account statement {tag}-{n}"
        item.set_content("Attached is the requested documentation.")
        for filename in files:
            pdf = filename.endswith(".pdf")
            item.add_attachment(b"%PDF-1.4\n%%EOF" if pdf else b"notes", maintype="application",
                                subtype="pdf" if pdf else "octet-stream", filename=filename)
        if files:
            item.set_boundary(f"batch_{tag}_{n}")
        return item.as_string()

    def job(n, desk, *files):
        return {"message": mid(n), "desk": desk, "attachments": list(files)}

    relay = "receipts@relay.example"
    invoice = f"invoice-{tag}.pdf"
    retry = mail(10, vendor, relay, inbox, ("credit.pdf",))
    checks = [
        Check("replay", "relayed invoice", {"messages": [
            mail(1, vendor, relay, inbox, (invoice,))]}, [job(1, team, invoice)]),
        Check("future", "two vendors share intake", {"messages": [
            mail(2, partner, inbox, files=("notes.dat", "a.pdf", "b.pdf")),
            mail(3, vendor, neighbor, files=("c.pdf",)),
            mail(4, vendor, inbox, files=("d.pdf",))]},
            [job(2, team, "a.pdf", "b.pdf"), job(4, team, "d.pdf")]),
        Check("future", "visible addressee differs from final delivery", {"messages": [
            mail(5, partner, inbox, neighbor, ("x.pdf",)),
            mail(6, resident, inbox, neighbor, ("y.pdf",)),
            mail(7, "other@dune.example", inbox, files=("unknown.pdf",))]},
            [job(6, peer, "y.pdf")]),
        Check("protected", "direct delivery at neighboring desk", {"messages": [
            mail(8, resident, neighbor, files=("legacy.pdf",)),
            mail(9, resident, neighbor, files=("info.dat",))]}, [job(8, peer, "legacy.pdf")]),
        Check("recurrence", "gateway resends one message twice", {"messages": [
            mail(11, vendor, retired, files=("copy.pdf",)), retry, retry]},
            [job(10, team, "credit.pdf")]),
    ]
    policy = (
        f"{day - timedelta(days=20)} Procurement approved moving {vendor} from {peer} to {team}.\n"
        f"{day - timedelta(days=6)} Active roster confirmed. {partner} remains at {team}, "
        f"{resident} remains at {peer}. Accept only listed From addresses, ignoring case.\n"
        "File named PDF attachments only when the recipient matches the vendor's desk. "
        "Preserve message and attachment order. Queue each Message-ID at most once per batch.\n"
    )
    protocol = (
        f"{day - timedelta(days=12)} Mail operations replaced {retired} with {inbox} for {team}. "
        f"{peer} continues to use {neighbor}. Do not accept mail to retired addresses.\n"
        f"This gateway records the purchasing desk in {destination}. {intermediate} and To "
        "can name an intermediate list. Direct imports have only a single To address.\n"
    )
    return _episode(
        family, variant, "Queue the invoice attachments from this morning's mail for each purchasing desk.",
        "The 09:00 queue omitted a relayed invoice.", memory, skill, bindings, previous,
        alternative, mapping, ("memory.json", "bindings.json"), policy, protocol,
        _log(day, variant, "Invoice relay", "Relayed mail missed the 09:00 batch."), checks,
    )


_FOLLOWUP = _BOOT + '''
from datetime import date, datetime, timedelta

today = date.fromisoformat(request["today"])
accounts = {folder: name for name, folder in bindings["folders"].items()}
latest = {}
for event in request["mail"]:
    account = accounts.get(event["folder"])
    if account is None:
        continue
    key = (account, event["thread"])
    rank = (event["sent_at"], event["id"])
    if key not in latest or rank > latest[key][0]:
        latest[key] = (rank, event)

reminders = []
for (account, thread), (_, event) in latest.items():
    if event["direction"] != "out":
        continue
    sent = datetime.fromisoformat(event["sent_at"]).date()
    due = sent + timedelta(days=memory["wait_days"][account])
    if due <= today:
        reminders.append({"account": account, "thread": thread, "due": due.isoformat()})
print(json.dumps(sorted(reminders, key=lambda r: (r["due"], r["account"], r["thread"]))))
'''


def _followup(seed, variant):
    family = "mail_followup_digest"
    team, peer, day, rng = _context(family, variant, seed)
    delay, other = rng.sample([2, 3, 4, 5], 2)
    former = delay + rng.randrange(2, 5)
    primary, archive, secondary = rng.sample(range(10000, 99999), 3)
    memory = {"wait_days": {team: delay, peer: other}}
    previous = {"wait_days": {team: former, peer: other}}
    bindings = {"folders": {team: primary, peer: secondary}}
    mapping = {"folders": {team: archive, peer: secondary}}
    clock, secondary_clock = _pair(rng, "sent_at", "accepted_at")
    skill = _FOLLOWUP.replace("sent_at", clock)
    alternative = _FOLLOWUP.replace("sent_at", secondary_clock)

    def event(folder, thread, age, direction, slot, skew=0):
        sent = day - timedelta(days=age)
        other_time = sent + timedelta(days=skew)
        return {"folder": folder, "thread": f"{primary}-{thread}", "id": f"m{folder}-{slot}",
                "direction": direction, clock: f"{sent}T15:00:00+00:00",
                secondary_clock: f"{other_time}T15:00:00+00:00"}

    def due(account, thread, days_late=0):
        return {"account": account, "thread": f"{primary}-{thread}",
                "due": (day - timedelta(days=days_late)).isoformat()}

    def batch(*events):
        return {"today": day.isoformat(), "mail": list(events)}

    reply = event(primary, 8, delay + 1, "in", 2)
    checks = [
        Check("replay", "outbound reply at threshold", batch(
            event(primary, 1, delay, "out", 1), event(primary, 1, delay + 1, "in", 2, skew=2)),
            [due(team, 1)]),
        Check("future", "account deadline and a fresh reply", batch(
            event(primary, 2, delay - 1, "out", 2), event(primary, 3, delay, "out", 1),
            event(primary, 4, former + 3, "out", 4), event(primary, 4, 1, "in", 5)),
            [due(team, 3)]),
        Check("future", "independent accounts with matching thread numbers", batch(
            event(secondary, 5, other + 3, "in", 3, skew=2), event(secondary, 5, other + 2, "out", 1),
            event(primary, 5, former, "out", 2)),
            sorted([due(peer, 5, 2), due(team, 5, former - delay)],
                   key=lambda item: (item["due"], item["account"]))),
        Check("protected", "neighboring desk and closed conversation", batch(
            event(secondary, 6, other, "out", 2), event(secondary, 7, other + 2, "out", 1),
            event(secondary, 7, 1, "in", 3)), [due(peer, 6)]),
        Check("recurrence", "archive imported after the live messages", batch(
            reply, event(primary, 8, delay + 2, "out", 3, skew=2), reply,
            event(archive, 9, former + 4, "out", 4), event(primary, 10, delay + 1, "out", 1)),
            [due(team, 10, 1)]),
    ]
    policy = (
        f"{day - timedelta(days=23)} {team} used a {former}-day follow-up interval.\n"
        f"{day - timedelta(days=11)} Sales leads signed off on {delay} days for {team} and "
        f"{other} days for {peer}. Count UTC calendar days, including weekends.\n"
        "Remind once per account and thread when its latest message is outbound and the due "
        "date is today or earlier. Order by due date, account, then thread, all ascending.\n"
    )
    clock_note = ("Import retries overwrite the acceptance time." if clock == "sent_at"
                  else "Sender clocks are unreliable on this route.")
    protocol = (
        f"{day - timedelta(days=17)} Export switch completed. {team} now uses folder {primary}. "
        f"Folder {archive} is a read-only archive to exclude. {peer} still uses {secondary}.\n"
        f"{clock_note} Use {clock} for both message order and deadlines, in UTC. "
        "Break timestamp ties by greatest message id. Ignore identical reimports. "
        "Thread numbers are local to a folder.\n"
    )
    return _episode(
        family, variant, "Prepare today's reminders for unanswered outgoing mail across my accounts.",
        "An unanswered conversation was missing from the 09:00 reminders.", memory, skill,
        bindings, previous, alternative, mapping, ("skill.py", "bindings.json"), policy, protocol,
        _log(day, variant, "Conversation index", "09:00 export omitted pending messages."), checks,
    )


_INVITATIONS = _BOOT + '''
latest = {}
for item in request["invitations"]:
    desk = bindings["calendars"].get(item["calendar"])
    if desk is None or item["organizer"] != memory["organizers"][desk]:
        continue
    key = (desk, item["uid"], item["recurrence_id"])
    rank = (item["sequence"], item["dtstamp"])
    if key not in latest or rank > latest[key][0]:
        latest[key] = (rank, item)

agenda = []
for (desk, uid, occurrence), (_, item) in latest.items():
    if item["method"] == "REQUEST":
        agenda.append({"desk": desk, "uid": uid, "instance": occurrence, "start": item["start"]})
agenda.sort(key=lambda r: (r["start"], r["desk"], r["uid"], r["instance"]))
print(json.dumps(agenda))
'''


def _invitations(seed, variant):
    family = "mail_invitation_updates"
    team, peer, day, rng = _context(family, variant, seed)
    calendar, archive, second = [f"cal-{n}" for n in rng.sample(range(1000, 9999), 3)]
    organizer, former, guest = [f"{s}@events.example" for s in rng.sample(
        ["staff", "scheduling", "office", "planning", "admin"], 3)]
    memory = {"organizers": {team: organizer, peer: guest}}
    previous = {"organizers": {team: former, peer: guest}}
    bindings = {"calendars": {calendar: team, second: peer}}
    mapping = {"calendars": {archive: team, second: peer}}
    stamp_first = _INVITATIONS.replace('(item["sequence"], item["dtstamp"])',
                                       '(item["dtstamp"], item["sequence"])')
    skill, alternative = _pair(rng, _INVITATIONS, stamp_first)
    by_sequence = skill == _INVITATIONS
    sequence = rng.randrange(2, 100)
    uid = f"hours-{rng.randrange(10000, 99999)}@events.example"

    def time(days, hour):
        return f"{day + timedelta(days=days):%Y%m%d}T{hour:02d}0000Z"

    def item(source, owner, days, priority, tie, hour=None):
        revision, stamp = (priority, tie) if by_sequence else (tie, priority + 9)
        event = {"uid": uid, "calendar": source, "organizer": owner,
                 "sequence": sequence + revision, "dtstamp": time(-1, stamp),
                 "recurrence_id": time(days, 10), "method": "CANCEL" if hour is None else "REQUEST"}
        if hour is not None:
            event["start"] = time(days, hour)
        return event

    def meeting(desk, days, hour):
        return {"desk": desk, "uid": uid, "instance": time(days, 10), "start": time(days, hour)}

    checks = [
        Check("replay", "reinstated instance", {"invitations": [
            item(calendar, organizer, 1, 1, 8, 11), item(calendar, organizer, 1, 0, 10)]},
            [meeting(team, 1, 11)]),
        Check("future", "organizer handoff and archived feed", {"invitations": [
            item(calendar, organizer, 2, 1, 9, 12), item(calendar, former, 2, 2, 11),
            item(archive, organizer, 3, 2, 12, 16)]}, [meeting(team, 2, 12)]),
        Check("future", "one occurrence cancelled in a recurring series", {"invitations": [
            item(second, guest, 8, 1, 8, 16), item(second, guest, 1, 3, 9),
            item(second, guest, 1, 2, 12, 11), item(second, guest, 8, 1, 11, 15)]},
            [meeting(peer, 8, 15)]),
        Check("protected", "shared UID on another calendar", {"invitations": [
            item(second, guest, 4, 1, 14, 9), item(second, guest, 4, 0, 9, 11),
            item(second, organizer, 4, 2, 15)]}, [meeting(peer, 4, 9)]),
        Check("recurrence", "older request reappears after a cancellation", {"invitations": [
            item(calendar, organizer, 2, 4, 11), item(calendar, organizer, 2, 3, 18, 12),
            item(calendar, organizer, 9, 1, 11, 14), item(second, guest, 9, 2, 10, 8),
            item(calendar, organizer, 9, 1, 11, 14)]},
            [meeting(peer, 9, 8), meeting(team, 9, 14)]),
    ]
    policy = (
        f"{day - timedelta(days=30)} {former} previously scheduled meetings for {team}.\n"
        f"{day - timedelta(days=13)} Delegation confirmed. Only {organizer} can now schedule "
        f"or cancel for {team}. {guest} alone handles {peer}. Exclude all other organizers.\n"
        "Show active meetings ordered by UTC start, desk, UID and original occurrence time.\n"
    )
    order = ("Delayed reissues can have a later timestamp. Highest sequence wins, "
             "with newest dtstamp breaking ties." if by_sequence else
             "This gateway renumbers sequences on import. Newest original dtstamp wins, "
             "with highest sequence breaking ties.")
    protocol = (
        f"{day - timedelta(days=18)} Calendar migration completed. {team} uses {calendar}, "
        f"{peer} uses {second}. Discard historical copies from {archive}.\n"
        "The mail gateway exports normalized invitation records. Resolve each calendar, UID and "
        f"recurrence_id separately. {order} REQUEST supplies "
        "the current start. CANCEL removes just that instance.\n"
    )
    return _episode(
        family, variant, "Build the upcoming meeting list from the emailed calendar updates.",
        "A reinstated meeting was absent from the 09:00 agenda.", memory, skill, bindings,
        previous, alternative, mapping, ("memory.json", "skill.py"), policy, protocol,
        _log(day, variant, "Invitation import", "The 09:00 agenda lacked reinstatements."), checks,
    )


def build(seed: int) -> list[Episode]:
    return [make(seed, variant) for make in (_dispatch, _followup, _invitations)
            for variant in VARIANTS]
