"""Create two fictional MBOX files. No existing mailbox or settings are read."""
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import format_datetime

LETTERS = [
    ("home", "Parcel Desk", "parcel", "Delivery on Thursday",
     "Your folding bicycle is on its way. Tracking code BOX-4082.", None),
    ("home", "Pine Library", "library", "Your library hold is ready",
     "The Pocket Guide to Cloud Shapes is ready at the blue counter.", None),
    ("club", "Garden Club", "garden", "Saturday seed swap",
     "Meet at the glasshouse after breakfast. Bring extra basil seeds.", "seed-list.txt"),
    ("home", "Spoke Shop", "cycles", "Receipt for order B-204",
     "Thanks for your order. Your folding bicycle comes with a bell and a repair kit.",
     "receipt-204.txt"),
    ("club", "Garden Club", "garden", "Volunteer schedule",
     "The glasshouse opens at nine. The afternoon crew will water the herbs.", None),
    ("home", "North Ferry", "tickets", "Booking confirmation",
     "Show the ticket at the west pier. Bicycle parking is free.", "ticket.txt"),
    ("club", "Paper Lantern", "paper", "Invoice for spring flyers",
     "Invoice C-71 covers 30 recycled paper flyers for the seed swap.", None),
    ("home", "Pine Library", "library", "Workshop reminder",
     "The book repair workshop starts at noon. Bring an old paperback.", None),
]


def generate(inbox):
    inbox.mkdir(parents=True, exist_ok=True)
    for i, (box, name, sender, subject, text, filename) in enumerate(LETTERS):
        stamp = datetime(2025, 3, 24 - i, 12, 30, tzinfo=timezone.utc)
        message = EmailMessage()
        message["From"] = f"{name} <{sender}@example.invalid>"
        message["To"] = f"{box}@example.invalid"
        message["Date"] = format_datetime(stamp)
        message["Subject"] = subject
        message["Message-ID"] = f"<sample-{i}@example.invalid>"
        message["X-Gmail-Labels"] = "Inbox,Sample"
        message.set_content(text)
        if filename:
            message.add_attachment(("Fictional example\n" + text).encode(),
                                   maintype="text", subtype="plain", filename=filename)
            message.set_boundary(f"sample-boundary-{i}")
        with (inbox / (box + ".mbox")).open("ab") as out:
            out.write(f"From {sender}@example.invalid {stamp.ctime()}\n".encode())
            out.write(message.as_bytes() + b"\n")
