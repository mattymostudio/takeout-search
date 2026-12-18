"""Run Takeout Search on the local computer with Python 3.11 or newer."""
import argparse
import json
import os
import secrets
import sqlite3
import sys
import tempfile
import webbrowser
import zipfile
import zlib
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote

import archive
import sample

ROOT = Path(__file__).resolve().parent
ASSETS = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
          "/style.css": ("style.css", "text/css")}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # Avoid logging requests, search strings or message IDs.

    def reply(self, body, kind="application/json", status=200, name=None):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; script-src 'self'; style-src 'self'; "
                         "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        if name:
            self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + quote(name))
        self.end_headers()
        self.wfile.write(body)

    def error(self, status, message):
        self.reply({"error": message}, status=status)

    def local(self):
        host = f"127.0.0.1:{self.server.server_port}"
        return (self.headers.get("Host") == host and
                self.headers.get("Origin", "http://" + host) == "http://" + host)

    def do_GET(self):
        if not self.local():
            return self.error(403, "Use the address printed in the terminal.")
        if self.path not in ASSETS:
            return self.error(404, "Page not found.")
        filename, kind = ASSETS[self.path]
        self.reply((ROOT / filename).read_bytes(), kind + "; charset=utf-8")

    def do_POST(self):
        key = self.headers.get("X-Archive-Key", "").encode()
        if (not self.local() or self.headers.get("Sec-Fetch-Site") == "cross-site" or
                not secrets.compare_digest(self.server.key.encode(), key)):
            return self.error(403, "Open the current link from the terminal.")
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 16384 or self.headers.get_content_type() != "application/json":
                raise ValueError
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError
            with closing(archive.connect(self.server.folder)) as db:
                if self.path == "/api/info":
                    boxes = [dict(r) for r in db.execute("SELECT id,name,count FROM boxes ORDER BY id")]
                    self.reply({"demo": self.server.demo, "boxes": boxes, "page": archive.PAGE})
                elif self.path == "/api/search":
                    self.reply(archive.search(db, data))
                elif self.path == "/api/message":
                    self.reply(archive.detail(db, int(data["id"])))
                elif self.path == "/api/file":
                    part = int(data["part"]) if "part" in data else None
                    name, blob = archive.download(db, int(data["id"]), part)
                    self.reply(blob, "application/octet-stream", name=name)
                else:
                    self.error(404, "Page not found.")
        except (BrokenPipeError, ConnectionResetError):
            return
        except (KeyError, IndexError):
            self.error(404, "Message or attachment unavailable. Check the source and rebuild.")
        except (OSError, RuntimeError, zipfile.BadZipFile, EOFError, zlib.error):
            self.error(409, "Restore the original mailbox or ZIP, or rebuild the index.")
        except (ValueError, TypeError, AttributeError, OverflowError, sqlite3.Error):
            self.error(400, "Check your words, dates and filters. Try a simpler search.")


def server(folder, port, demo):
    http = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    http.folder = folder
    http.demo = demo
    http.key = secrets.token_urlsafe(32)
    return http


def serve(folder, args, demo=False):
    if not (folder / "mail.sqlite3").is_file():
        raise ValueError("No index yet. Stage your mail and run the index command first.")
    with server(folder, args.port, demo) as http:
        url = f"http://127.0.0.1:{http.server_port}/#{http.key}"
        print("Fictional sample mail" if demo else "Private mail archive")
        print("Keep this window open. Press Ctrl+C here to stop.")
        print("Open this private link on this computer only:\n" + url, flush=True)
        if not args.no_open:
            try:
                webbrowser.open(url)
            except webbrowser.Error:
                pass
        http.serve_forever()


def main():
    if sys.version_info < (3, 11):
        sys.exit("Install Python 3.11 or newer and run this again.")
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", nargs="?", choices=["demo", "setup", "index", "serve", "start"])
    parser.add_argument("--port", type=int, default=8787, help="Local port. Use 0 for a free port.")
    parser.add_argument("--no-open", action="store_true", help="Only print the browser link.")
    parser.add_argument("--data", type=Path, default=Path.home() / "TakeoutSearch",
                        help="Private data directory, separate from the code.")
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("The port must be between 0 and 65535.")
    if not args.command:
        print("\nTakeout Search\n\n1   Try fictional mail\n2   Prepare my inbox folder"
              "\n3   Build my index and open search\n4   Open my existing index\n")
        choice = input("Choose 1–4 [1]: ").strip() or "1"
        args.command = {"1": "demo", "2": "setup", "3": "start", "4": "serve"}.get(choice)
        if not args.command:
            parser.error("Choose a number from 1 to 4.")
    if args.command == "demo":
        with tempfile.TemporaryDirectory(prefix="sample-mail-") as tmp:
            folder = Path(tmp)
            sample.generate(folder / "inbox")
            archive.build(folder)
            serve(folder, args, demo=True)
        return
    folder = args.data.expanduser().resolve()
    if folder.is_relative_to(ROOT):
        parser.error("Choose a private data directory outside the app folder.")
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    inbox = folder / "inbox"
    inbox.mkdir(exist_ok=True, mode=0o700)
    if args.command == "setup":
        print(f"Copy your Takeout ZIP files or extracted MBOX files into:\n{inbox}")
        print("Then run again and choose 3.")
        if sys.stdin.isatty() and len(sys.argv) == 1:
            input("Press Return to close.")
    if args.command in ("index", "start"):
        print("Reading mail from", inbox)
        count = archive.build(folder)
        print(f"Indexed {count:,} messages.")
    if args.command in ("serve", "start"):
        serve(folder, args)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped.")
    except sqlite3.OperationalError as exc:
        if "fts5" in str(exc).lower():
            sys.exit("SQLite FTS5 is missing. Use a Python build with FTS5. See README.md.")
        sys.exit(f"Database error: {exc}. Check free space and folder access.")
    except (zipfile.BadZipFile, zlib.error, EOFError):
        sys.exit("Incomplete or damaged ZIP. Finish downloading every part and try again.")
    except (OSError, ValueError, sqlite3.Error, RuntimeError) as exc:
        sys.exit(f"Could not finish: {exc}")
