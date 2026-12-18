"""Only synthetic fixtures. Run with python3 -m unittest -v."""
import http.client
import json
import tempfile
import threading
import unittest
import zipfile
from contextlib import closing, redirect_stdout
from io import StringIO
from pathlib import Path

import archive
import sample
import search


class MailTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.inbox = self.folder / "inbox"
        sample.generate(self.inbox)
        self.output = StringIO()
        self.enterContext(redirect_stdout(self.output))

    def build(self):
        archive.build(self.folder)
        db = archive.connect(self.folder)
        self.addCleanup(db.close)
        return db

    def test_queries(self):
        db = self.build()
        for options, expected in [
            ({}, 8), ({"q": '"folding bicycle"'}, 2), ({"q": "bicycle", "attached": True}, 2),
            ({"q": '"folding bicycle"', "attached": True}, 1),
            ({"q": "receipt-204.txt"}, 1), ({"q": "example.invalid"}, 8),
            ({"q": "glasshouse", "sender": "GARDEN"}, 2), ({"q": "flyers", "receipts": True}, 1),
            ({"receipts": True}, 2), ({"attached": True}, 3), ({"box": "1"}, 3),
            ({"after": "2025-03-22", "before": "2025-03-22"}, 1), ({"q": "missing"}, 0),
        ]:
            with self.subTest(options=options):
                self.assertEqual(archive.search(db, options)["total"], expected)
        self.assertEqual(archive.search(db, {"offset": 6})["results"][0]["day"], "2025-03-18")
        self.assertFalse(archive.search(db, {"sender": "%"})["total"])

    def test_zip_parts_and_downloads(self):
        for i, f in enumerate(self.inbox.glob("*.mbox")):
            with zipfile.ZipFile(self.inbox / f"part-{i}.zip", "w", zipfile.ZIP_DEFLATED) as z:
                z.writestr("Takeout/Other/notes.txt", "ignored")
                z.writestr("../../outside.mbox", f.read_bytes())
            f.unlink()
        db = self.build()
        self.assertFalse((self.folder / "outside.mbox").exists())
        self.assertEqual(archive.search(db, {})["total"], 8)
        hits = archive.search(db, {"attached": True})["results"]
        self.assertEqual(len(hits), 3)
        for row in hits:
            mid = row["id"]
            file = archive.detail(db, mid)["files"][0]
            name, content = archive.download(db, mid, file["part"])
            self.assertEqual(name, file["name"])
            self.assertTrue(content.startswith(b"Fictional example"))
            self.assertTrue(archive.download(db, mid)[1].startswith(b"From:"))
            with self.assertRaises(KeyError):
                archive.download(db, mid, 999)

    def test_changed_source(self):
        db = self.build()
        mid = archive.search(db, {"q": "bell"})["results"][0]["id"]
        f = self.inbox / "home.mbox"
        f.write_bytes(f.read_bytes().replace(b"bell", b"ring"))
        with self.assertRaises(OSError):
            archive.download(db, mid)
        self.assertIn("bell", archive.detail(db, mid)["body"])

    def test_failed_rebuild_preserves_old_index(self):
        archive.build(self.folder)
        (self.inbox / "broken.mbox").write_bytes(b"not an mbox")
        with self.assertRaises(ValueError):
            archive.build(self.folder)
        with closing(archive.connect(self.folder)) as db:
            self.assertEqual(archive.search(db, {})["total"], 8)
        self.assertFalse(list(self.folder.glob("build-*")))

    def test_broken_zip_and_empty_inbox(self):
        self.inbox.rename(self.folder / "other")
        self.inbox.mkdir()
        with self.assertRaises(ValueError):
            archive.build(self.folder)
        (self.inbox / "export.zip").write_bytes(b"broken")
        with self.assertRaises(zipfile.BadZipFile):
            archive.build(self.folder)
        self.assertFalse((self.folder / "mail.sqlite3").exists())

    def test_html_dates_and_escaped_from(self):
        raw = (b"From 123456@example.invalid Mon Mar 24 12:30:00 +0000 2025\r\n"
               b"Subject: =?utf-8?Q?Caf=C3=A9?=\r\nDate: nonsense\r\n"
               b"Content-Type: text/html; charset=utf-8\r\n\r\n"
               b"<style>hidden</style><p>Tea &amp; cake</p><script>hidden</script>\r\n"
               b">From here\r\nFrom a book\r\n")
        (self.inbox / "odd.MBOX").write_bytes(raw)
        db = self.build()
        rows = archive.search(db, {"q": "cafe"})["results"]
        self.assertEqual(len(rows), 1)
        item = archive.detail(db, rows[0]["id"])
        self.assertIsNone(item["day"])
        self.assertIn("Tea & cake", item["body"])
        self.assertNotIn("hidden", item["body"])
        self.assertIn(b"\nFrom here", archive.download(db, item["id"])[1])

    def test_server(self):
        archive.build(self.folder)
        srv = search.server(self.folder, 0, True)
        self.addCleanup(srv.server_close)
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(srv.shutdown)
        self.assertEqual(srv.server_address[0], "127.0.0.1")

        def fetch(path, code, data=None, **headers):
            with closing(http.client.HTTPConnection("127.0.0.1", srv.server_port, timeout=5)) as c:
                h = {"Content-Type": "application/json", "X-Archive-Key": srv.key} | headers
                if data is None:
                    c.request("GET", path, headers=h)
                else:
                    c.request("POST", path, json.dumps(data), h)
                r = c.getresponse()
                self.assertEqual(r.status, code)
                self.assertEqual(r.getheader("Cache-Control"), "no-store")
                self.assertIn("frame-ancestors 'none'", r.getheader("Content-Security-Policy"))
                return r.read()

        for path in ("/", "/app.js", "/style.css"):
            self.assertNotIn(srv.key.encode(), fetch(path, 200))
        for path in ("/mail.sqlite3", "/.git/config", "/../inbox/home.mbox", "/api/info"):
            fetch(path, 404)
        for headers in [{"Host": "outside.invalid"}, {"Origin": "https://outside.invalid"},
                        {"Sec-Fetch-Site": "cross-site"}, {"X-Archive-Key": ""}]:
            fetch("/api/search", 403, {}, **headers)
        info = fetch("/api/info", 200, {})
        self.assertNotIn(str(self.folder).encode(), info)
        self.assertTrue(json.loads(info)["demo"])
        hit = json.loads(fetch("/api/search", 200, {"q": "receipt"}))["results"][0]
        msg = json.loads(fetch("/api/message", 200, {"id": hit["id"]}))
        self.assertIn(b"Fictional example", fetch("/api/file", 200, {
            "id": msg["id"], "part": msg["files"][0]["part"]}))
        fetch("/api/file", 404, {"id": 999})
        fetch("/api/search", 400, {"after": "not-a-date"})


if __name__ == "__main__":
    unittest.main()
