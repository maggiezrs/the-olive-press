"""Send one verified issue per mailbox using a durable, fail-closed reservation."""
from datetime import datetime
from email.message import EmailMessage
from email.utils import parseaddr
from hashlib import sha256
from pathlib import Path
import os
import smtplib
import ssl
import subprocess
import sys
from zoneinfo import ZoneInfo

from publish import ROOT, iso, label, verify

PUBLIC = "https://maggiezrs.github.io/the-olive-press"


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def message(day, sender, recipient):
    mail = EmailMessage()
    mail["From"] = sender
    mail["To"] = recipient
    mail["Subject"] = f"The Olive Press — {label(day)}"
    mail.set_content(f"{PUBLIC}/editions/{day}.html\n")
    return mail


def deliver(output, requested):
    day = iso(requested or datetime.now(ZoneInfo("America/Vancouver")).date().isoformat())
    if not (ROOT / "content" / f"{day}.json").exists():
        raise ValueError("No structured edition for the requested date")
    verify(PUBLIC, output, attempts=1)
    sender = os.environ["OLIVE_GMAIL_FROM"]
    recipient = os.environ["OLIVE_RECIPIENT"]
    for address in (sender, recipient):
        if parseaddr(address)[1] != address or "@" not in address or any(c.isspace() for c in address):
            raise ValueError("Invalid mailbox configuration")
    mail = message(day, sender, recipient)
    # The newsletter has one configured recipient. A date-only key keeps addresses
    # out of the repository and prevents a configuration edit from resending an issue.
    lock = f"refs/tags/olive-delivery-claimed/{day}"
    sent = f"refs/tags/olive-delivery-sent/{day}"
    existing = git("ls-remote", "--refs", "origin", lock, sent)
    if sent in existing:
        print(f"{day} was already accepted by Gmail.")
        return
    if lock in existing:
        raise RuntimeError(f"Unresolved delivery claim for {day}. Check Gmail Sent before retrying.")
    # Use a unique annotated object so concurrent pushes can never both succeed
    # as no-op updates, even when they publish the same commit.
    claim_id = sha256(os.urandom(32)).hexdigest()
    local_tag = f"olive-claim-{claim_id}"
    git("-c", "user.name=Olive Press", "-c", "user.email=github-actions[bot]@users.noreply.github.com",
        "tag", "-a", local_tag, "-m", f"Delivery claim for {day}")
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=25, context=ssl.create_default_context()) as smtp:
        try:
            smtp.login(sender, os.environ["OLIVE_GMAIL_APP_PASSWORD"])
        except smtplib.SMTPException:
            raise RuntimeError("Gmail authentication failed") from None
        git("push", "origin", f"refs/tags/{local_tag}:{lock}")
        try:
            smtp.send_message(mail, from_addr=sender, to_addrs=[recipient])
        except (OSError, smtplib.SMTPException):
            raise RuntimeError(f"Gmail submission for {day} needs reconciliation in Sent.") from None
        git("push", "origin", f"refs/tags/{local_tag}:{sent}")
        print(f"Gmail accepted {day}.")


if __name__ == "__main__":
    deliver(Path(sys.argv[1]), sys.argv[2] if len(sys.argv) > 2 else "")
