"""Build a local SQLite index from read-only Takeout mailboxes."""
import hashlib
import io
import json
import os
import re
import shlex
import sqlite3
import tempfile
import zipfile
from contextlib import closing, contextmanager
from datetime import date, timezone
from email import policy
from email.parser import BytesParser
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path

SCHEMA = """
CREATE TABLE boxes(id INTEGER PRIMARY KEY, path TEXT, member INTEGER, name TEXT, count INTEGER);
CREATE TABLE messages(
 id INTEGER PRIMARY KEY, box INTEGER, start INTEGER, length INTEGER, digest TEXT,
 day TEXT, subject TEXT, sender TEXT, recipients TEXT, labels TEXT, body TEXT,
 files TEXT, names TEXT, has_file INTEGER
);
CREATE INDEX newest ON messages(day DESC, id DESC);
CREATE INDEX mailbox ON messages(box, day DESC, id DESC);
CREATE VIRTUAL TABLE words USING fts5(
 subject, sender, recipients, labels, body, names,
 content='messages', content_rowid='id', tokenize='unicode61 remove_diacritics 2'
);
"""
PAGE = 40
# A bare "From " inside a body isn't enough to start a new message.
SEPARATOR = re.compile(rb"^From .{0,900}\d{1,2}:\d{2}(?::\d{2})?.{0,80}\d{4}(?: [^\r\n]*)?\r?\n?$")


class TextOnly(HTMLParser):
    def __init__(self):
        super().__init__()
        self.text = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "head"):
            self.hidden += 1
        if tag in ("p", "div", "br", "li", "tr", "blockquote"):
            self.text.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "head"):
            self.hidden = max(0, self.hidden - 1)

    def handle_data(self, data):
        if not self.hidden:
            self.text.append(data)


def decode_text(part):
    data = part.get_payload(decode=True) or b""
    try:
        return data.decode(part.get_content_charset() or "utf-8", errors="replace")
    except (LookupError, UnicodeError):
        return data.decode("utf-8", errors="replace")


def file_bytes(part):
    if part.get_content_type() == "message/rfc822" and part.is_multipart():
        return part.get_payload(0).as_bytes()
    return part.get_payload(decode=True)


def parts(message):
    """Keep attached email separate from the body of its parent."""
    if message.get_filename() or message.get_content_disposition() == "attachment":
        yield message, True
    elif message.is_multipart():
        for child in message.iter_parts():
            yield from parts(child)
    else:
        yield message, False


def parse(raw):
    msg = BytesParser(policy=policy.default).parsebytes(raw)
    try:
        stamp = parsedate_to_datetime(str(msg.get("Date", "")))
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        day = stamp.astimezone(timezone.utc).date().isoformat()
    except (TypeError, ValueError, OverflowError, IndexError):
        day = None
    plain, html, files = [], [], []
    for i, (part, attached) in enumerate(parts(msg)):
        if attached:
            name = part.get_filename() or f"attachment-{i}.bin"
            files.append({"part": i, "name": name})
        elif part.get_content_type() == "text/plain":
            plain.append(decode_text(part))
        elif part.get_content_type() == "text/html":
            html.append(decode_text(part))
    body = "\n".join(plain).strip()
    if not body and html:
        parser = TextOnly()
        parser.feed("\n".join(html))
        parser.close()
        body = "\n".join(line.strip() for line in "".join(parser.text).splitlines() if line.strip())
    recipients = ", ".join(str(v) for key in ("To", "Cc") for v in msg.get_all(key, []))
    return (day, str(msg.get("Subject", "")), str(msg.get("From", "")), recipients,
            str(msg.get("X-Gmail-Labels", "")), body, json.dumps(files),
            "\n".join(f["name"] for f in files), bool(files))


def sources(inbox):
    for path in sorted(inbox.rglob("*")):
        if path.is_symlink() or not path.is_file() or path.name.startswith("._"):
            continue
        if path.suffix.lower() == ".mbox":
            yield path, None, path.name
        elif path.suffix.lower() == ".zip":
            with zipfile.ZipFile(path) as archive:
                for i, item in enumerate(archive.infolist()):
                    name = Path(item.filename).name
                    if name.lower().endswith(".mbox") and not name.startswith("._"):
                        yield path, i, name


@contextmanager
def stream(path, member):
    # No ZIP member paths are ever written to the filesystem.
    if member is None:
        with path.open("rb") as handle:
            yield handle
    else:
        with zipfile.ZipFile(path) as archive:
            info = archive.infolist()[member]
            with archive.open(info) as source, io.BufferedReader(source, 262144) as handle:
                yield handle


def messages(handle):
    offset = 0
    chunk = bytearray()
    for line in handle:
        if line.startswith(b"From ") and SEPARATOR.match(line):
            if chunk:
                yield offset, bytes(chunk)
                offset += len(chunk)
                chunk.clear()
        elif not chunk:
            if not line.strip():
                offset += len(line)
                continue
            raise ValueError("Expected an MBOX envelope line. Check the staged mailbox format.")
        chunk.extend(line)
    if chunk:
        yield offset, bytes(chunk)


def eml(raw):
    return re.sub(rb"(?m)^>(>*From )", rb"\1", raw.partition(b"\n")[2])


def populate(db, inbox):
    db.executescript(SCHEMA)
    total = 0
    for box, (path, member, name) in enumerate(sources(inbox), 1):
        print(f"Reading mailbox {box}…", flush=True)
        db.execute("INSERT INTO boxes VALUES(?,?,?,?,0)", (box, str(path), member, name))
        original = path.stat()
        count = 0
        with stream(path, member) as handle:
            for count, (offset, raw) in enumerate(messages(handle), 1):
                try:
                    values = parse(eml(raw))
                except Exception as exc:
                    raise ValueError(f"Could not parse message {count} in mailbox {box}.") from exc
                digest = hashlib.sha256(raw).hexdigest()
                db.execute("INSERT INTO messages VALUES(NULL,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                           (box, offset, len(raw), digest, *values))
                total += 1
                if total % 1000 == 0:
                    db.commit()
                    print(f"Processed {total:,} messages", flush=True)
        current = path.stat()
        if (current.st_size, current.st_mtime_ns) != (original.st_size, original.st_mtime_ns):
            raise ValueError("An archive changed during indexing. Finish copying it and retry.")
        db.execute("UPDATE boxes SET count=? WHERE id=?", (count, box))
    if not total:
        raise ValueError("No messages found. Put ZIP files or extracted .mbox files in the inbox.")
    print(f"Building the search index for {total:,} messages…", flush=True)
    db.execute("INSERT INTO words(words) VALUES('rebuild')")
    db.execute("INSERT INTO words(words,rank) VALUES('integrity-check',1)")
    db.commit()
    return total


def build(folder):
    """Publish only a complete database. Keep the previous one on failure."""
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.TemporaryDirectory(dir=folder, prefix="build-") as scratch:
        dbfile = Path(scratch) / "mail.sqlite3"
        with closing(sqlite3.connect(dbfile)) as db:
            total = populate(db, folder / "inbox")
        os.replace(dbfile, folder / "mail.sqlite3")
    return total


def connect(folder):
    db = sqlite3.connect((folder / "mail.sqlite3").resolve().as_uri() + "?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    return db


def search(db, params):
    query = params.get("q", "").strip()
    try:
        tokens = shlex.split(query, comments=False)
    except ValueError:
        tokens = query.split()
    terms = ['"' + t.replace('"', '""') + '"' for t in tokens if re.search(r"[^\W_]", t)]
    if query and not terms:
        raise ValueError("Enter at least one letter or number.")
    if params.get("receipts"):
        terms.append('(invoice OR receipt OR "order confirmation" OR "payment confirmation")')
    clauses, args = [], []
    source = " FROM messages AS m"
    excerpt = "substr(m.body,1,160)"
    if terms:
        source += " JOIN words ON words.rowid=m.id"
        clauses.append("words MATCH ?")
        args.append(" AND ".join(terms))
        excerpt = "snippet(words,4,'','',' … ',22)"
    if params.get("box"):
        clauses.append("m.box=?")
        args.append(int(params["box"]))
    if params.get("sender"):
        clauses.append("instr(lower(m.sender),lower(?))>0")
        args.append(params["sender"].strip())
    if params.get("attached"):
        clauses.append("m.has_file=1")
    for key, op in (("after", ">="), ("before", "<=")):
        if params.get(key):
            clauses.append("m.day " + op + " ?")
            args.append(date.fromisoformat(params[key]).isoformat())
    if clauses:
        source += " WHERE " + " AND ".join(clauses)
    offset = max(0, int(params.get("offset", 0)))
    total = db.execute("SELECT count(*)" + source, args).fetchone()[0]
    rows = db.execute("SELECT m.id,m.box,m.subject,m.sender,m.day,m.has_file," +
                      excerpt + " AS snippet" + source +
                      " ORDER BY m.day DESC,m.id DESC LIMIT ? OFFSET ?", args + [PAGE, offset])
    return {"total": total, "offset": offset, "results": [dict(r) for r in rows]}


def detail(db, mid):
    row = db.execute("SELECT id,box,subject,sender,recipients,day,labels,body,files "
                     "FROM messages WHERE id=?", (mid,)).fetchone()
    if not row:
        raise KeyError
    return dict(row) | {"files": json.loads(row["files"])}


def download(db, mid, index=None):
    row = db.execute("SELECT b.path,b.member,m.start,m.length,m.digest FROM messages m "
                     "JOIN boxes b ON b.id=m.box WHERE m.id=?", (mid,)).fetchone()
    if not row:
        raise KeyError
    with stream(Path(row["path"]), row["member"]) as handle:
        handle.seek(row["start"])
        raw = handle.read(row["length"])
    if hashlib.sha256(raw).hexdigest() != row["digest"]:
        raise OSError("Source has changed")
    data = eml(raw)
    if index is None:
        return f"message-{mid}.eml", data
    msg = BytesParser(policy=policy.default).parsebytes(data)
    for i, (part, attached) in enumerate(parts(msg)):
        if attached and i == index:
            payload = file_bytes(part)
            if payload is None:
                raise ValueError("Unsupported attachment")
            name = part.get_filename() or f"attachment-{i}.bin"
            return re.sub(r'[^\w .()-]', '_', name).strip('. ')[:150] or "file.bin", payload
    raise KeyError
