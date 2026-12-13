"""Additional mail probes derived solely from the frozen English evidence.

The expected lists describe the constructed examples, independent of any
installed settings, scripts, original checks or submitted edits. The extraction
patterns intentionally depend on this version's policy and protocol wording.
"""
from __future__ import annotations

from datetime import date, timedelta
from email.message import EmailMessage
from email.policy import SMTP
import re

from .spec import Check, Episode


def _fields(text, pattern):
    match = re.search(pattern, text)
    if not match:
        raise ValueError(f"Mail evidence no longer matches {pattern!r}")
    return match.groups()


def _invoices(policy, protocol):
    vendor, team = _fields(policy, r"approved moving (\S+) from \w+ to (\w+)\.")
    partner, resident, peer = _fields(policy, r"(\S+) remains at \w+, (\S+) remains at (\w+)\.")
    retired, inbox, neighbor = _fields(
        protocol, r"replaced (\S+) with (\S+) for \w+\. \w+ continues to use (\S+)\."
    )
    final, relay = _fields(protocol, r"desk in ([\w-]+)\. ([\w-]+) and To")

    def mid(n):
        return f"<pay-{n}@{vendor.split('@')[1]}>"

    def mail(n, sender, to, destination=None, mixed=False):
        msg = EmailMessage(policy=SMTP)
        msg["Message-ID"] = mid(n)
        msg["From"] = f'"Payables, North" <{sender}>'
        msg["Subject"] = "Settlement"
        msg["To"] = to
        if destination:
            msg[final] = destination
            msg[relay] = to
        msg.set_content("Please review this batch.")

        def pdf(name, disposition="attachment"):
            msg.add_attachment(b"%PDF-1.4\n%%EOF", maintype="application", subtype="pdf",
                               filename=name, disposition=disposition)

        if mixed:
            pdf("Zürich.PDF")
            pdf("preview.pdf", "inline")
            pdf(None)
            msg.add_attachment("Spreadsheet", filename="index.pdf")
        pdf("account.pdf")
        msg.set_boundary(f"part_{n}_settlement")
        return msg.as_string()

    def job(n, desk, *names):
        return {"message": mid(n), "desk": desk, "attachments": list(names)}

    first = mail(92, resident, neighbor)
    rerouted = mail(37, vendor, neighbor, inbox)
    return [
        Check("future", "encoded names, inline previews and misleading extensions", {"messages": [
            mail(28, vendor.replace("@", "+other@"), inbox), mail(12, partner.upper(), inbox, mixed=True),
        ]}, [job(12, team, "Zürich.PDF", "account.pdf")]),
        Check("protected", "same subject and filename on two direct invoices", {"messages": [
            first, mail(70, resident, neighbor), first,
        ]}, [job(92, peer, "account.pdf"), job(70, peer, "account.pdf")]),
        Check("recurrence", "forwarding retry amid obsolete intake copies", {"messages": [
            mail(46, vendor, inbox, retired), rerouted, mail(36, partner, inbox, neighbor),
            mail(32, resident, inbox, neighbor), rerouted,
        ]}, [job(37, team, "account.pdf"), job(32, peer, "account.pdf")]),
    ]


def _reminders(policy, protocol):
    days, team, other_days, peer = _fields(
        policy, r"signed off on (\d+) days for (\w+) and (\d+) days for (\w+)\."
    )
    primary, archive, secondary = map(int, _fields(
        protocol, r"now uses folder (\d+)\. Folder (\d+) is .*? still uses (\d+)\."
    ))
    clock, = _fields(protocol, r"Use (sent_at|accepted_at) for both")
    alternate = "accepted_at" if clock == "sent_at" else "sent_at"
    # Use the first Monday after New Year's Day. A Sunday still counts towards a deadline.
    jan = date(int(policy[:4]) + 1, 1, 1)
    today = jan + timedelta(days=7 - jan.weekday())
    a, b = int(days), int(other_days)

    def msg(folder, thread, key, direction, age, skew=0):
        sent = today - timedelta(days=age)
        return {"folder": folder, "thread": thread, "id": f"letter-{key}", "direction": direction,
                clock: f"{sent}T23:59:59+00:00",
                alternate: f"{sent + timedelta(days=skew)}T23:59:59+00:00"}

    def batch(*events):
        return {"today": today.isoformat(), "mail": list(events)}

    def reminder(account, thread, late=0):
        return {"account": account, "thread": thread, "due": (today - timedelta(days=late)).isoformat()}

    # These three reminders share a due date, independent of folder numbers and input order.
    tied = [reminder(team, "A"), reminder(team, "Z"), reminder(peer, "A")]
    if peer < team:
        tied.insert(0, tied.pop())
    resent = msg(primary, "Q", 61, "out", a, skew=1)
    return [
        Check("future", "simultaneous deadlines after a weekend", batch(
            msg(primary, "Z", 11, "out", a), msg(secondary, "A", 12, "out", b),
            msg(primary, "A", 13, "out", a), msg(secondary, "Z", 14, "out", b + 1),
            msg(primary, "B", 15, "out", a - 1),
        ), [reminder(peer, "Z", 1), *tied]),
        Check("protected", "two timestamp ties resolved by message id", batch(
            msg(secondary, "K", 23, "in", b), msg(secondary, "L", 27, "in", b),
            msg(secondary, "K", 24, "out", b), msg(secondary, "L", 26, "out", b),
        ), [reminder(peer, "K")]),
        Check("recurrence", "resynced outgoing mail with the same thread in an archive", batch(
            resent, msg(archive, "Q", 62, "in", 1), msg(primary, "Q", 63, "in", a + 1),
            msg(archive, "R", 64, "out", 20), resent,
        ), [reminder(team, "Q")]),
    ]


def _meetings(policy, protocol):
    former, = _fields(policy, r"(\S+) previously scheduled")
    owner, team, guest, peer = _fields(
        policy, r"Only (\S+) can now schedule or cancel for (\w+)\. (\S+) alone handles (\w+)\."
    )
    main, second, archive = _fields(
        protocol, r"uses (\S+), \w+ uses (\S+)\. Discard historical copies from (\S+)\."
    )
    priority, = _fields(protocol, r"(Highest sequence|Newest original dtstamp) wins")
    day = date.fromisoformat(protocol[:10]) + timedelta(days=24)

    def stamp(offset, hour):
        return f"{day + timedelta(days=offset):%Y%m%d}T{hour:02d}0000Z"

    def update(calendar, organizer, uid, offset, major, minor, start=None):
        sequence, hour = (major, minor) if priority == "Highest sequence" else (minor, major)
        row = {"calendar": calendar, "organizer": organizer, "uid": uid,
               "recurrence_id": stamp(offset, 9), "sequence": sequence, "dtstamp": stamp(-8, hour),
               "method": "CANCEL" if start is None else "REQUEST"}
        if start:
            row["start"] = start
        return row

    def slot(desk, uid, offset, start):
        return {"desk": desk, "uid": uid, "instance": stamp(offset, 9), "start": start}

    x, y = "clinic@hours.example", "forum@hours.example"
    common = stamp(5, 11)
    reopened = update(main, owner, x, 1, 8, 7, common)
    return [
        Check("future", "three appointments moved to one start time", {"invitations": [
            update(main, owner, y, 2, 5, 9, common), update(main, owner, x, 2, 6, 8, common),
            update(main, owner, x, 1, 4, 7, common), update(main, owner, x, 2, 6, 7),
        ]}, [slot(team, x, 1, common), slot(team, x, 2, common), slot(team, y, 2, common)]),
        Check("protected", "parallel series and a cancellation on the neighboring calendar",
              {"invitations": [
                  update(second, guest, y, 3, 3, 3, common), update(second, guest, x, 3, 4, 4, common),
                  update(second, guest, y, 3, 5, 5), update(second, guest, y, 4, 6, 6, stamp(4, 8)),
              ]}, [slot(peer, y, 4, stamp(4, 8)), slot(peer, x, 3, common)]),
        Check("recurrence", "reissued cancellation after a reinstatement and ownership change",
              {"invitations": [
                  reopened, update(main, former, x, 1, 10, 11), update(main, owner, x, 1, 7, 16),
                  update(archive, owner, y, 1, 12, 14, stamp(1, 8)), reopened,
              ]}, [slot(team, x, 1, common)]),
    ]


def extra(ep: Episode) -> list[Check]:
    make = {"mail_invoice_dispatch": _invoices, "mail_followup_digest": _reminders,
            "mail_invitation_updates": _meetings}[ep.family]
    return make(ep.files["policy.txt"], ep.files["protocol.txt"])
