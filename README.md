# Takeout Search

Find an old receipt, a message or an attachment in a **Gmail export from Google Takeout**. Search runs on your computer using Python and SQLite. You can disconnect from the internet after downloading the app and your export.

Try the eight fictional messages first. The demo needs no Google account, API key or real email. It uses two temporary mailboxes and never opens your private index.

## 1. Download and try the demo

1. On this GitHub page, choose **Code → Download ZIP**. Extract the app ZIP. If someone sent you a copy, extract it and look for the folder containing `search.py`.
2. Install [Python 3.11 or newer](https://www.python.org/downloads/) if needed. The app uses the standard library, including SQLite with FTS5. There are no packages to install with pip.
3. Open a terminal **in the extracted app folder**. On a Mac, type `cd` followed by a space, drag the folder into Terminal and press Return. On Windows, open that folder in File Explorer, type `powershell` in the address bar and press Enter.
4. Run the demo command for your system.

| macOS or Linux | Windows PowerShell |
| --- | --- |
| `python3 search.py demo` | `py -3 search.py demo` |

A browser tab opens. Leave the terminal running. If the tab does not open, copy the **entire** link printed in the terminal into your browser, including the part after `#`. Keep this link private.

**Try it now.** Search for `"folding bicycle"` including the quotes. You should get two results. Check **With attachments** to narrow it to one. Select **Receipt for order B-204** and download `receipt-204.txt`. This is a fictional receipt.

Press **Ctrl+C** in the terminal to stop. Close the tab when you finish. Each launch gives you a fresh link.

Prefer a menu? Run `python3 search.py` or `py -3 search.py` without a command. You can also double-click **Start.command** on macOS or **Start.cmd** on Windows if your system allows it. If the launcher will not open, use the terminal instructions above.

## 2. Get your own Gmail export

1. Open [Google Takeout](https://takeout.google.com/) in the Google account you want to export. Choose your account data if prompted.
2. Clear the default product selection with **Deselect all**. Select **Mail** only. Leave all mail included, or use the Mail options to choose a smaller set of labels for a first test.
3. Choose **Next step**. Request a download link by email, a one-time export, and **ZIP** format. Choose a file size your computer can download. Google may split a large export into several ZIPs.
4. Choose **Create export**. When Google emails you, follow the link, sign in again if asked and download **every part**. Wait for each download to finish.
5. Save a backup somewhere private. A work or school administrator may restrict exports. See [Google’s download instructions](https://support.google.com/accounts/answer/3024190?hl=en) and [Gmail export details](https://support.google.com/mail/answer/10016932?hl=en).

This app reads a saved snapshot. It never signs in to Gmail, changes your mailbox or receives new messages automatically. Drive, Photos, Calendar and other Takeout products are outside its scope.

## 3. Stage your mail

Run the setup command once. It creates a separate folder in your home directory and prints the exact path.

| macOS or Linux | Windows PowerShell |
| --- | --- |
| `python3 search.py setup` | `py -3 search.py setup` |

Open that folder in Finder or File Explorer. On macOS use **Go → Go to Folder** and enter `~/TakeoutSearch/inbox`. On Windows enter `%USERPROFILE%\TakeoutSearch\inbox` in File Explorer.

**Copy one format into the inbox.** Use the original Takeout ZIPs for the simplest setup. For faster retrieval from large archives, extract each ZIP into a separate folder and copy only the `.mbox` files from `Takeout/Mail/`. If your browser already unzipped the download, use those MBOX files.

```text
TakeoutSearch/
  inbox/
    mailbox-one/
      takeout-001.zip
      takeout-002.zip
    mailbox-two/
      All Mail.mbox
```

Subfolders are optional. Keep each part or account separate to avoid replacing files with the same name. Do not stage both the ZIP and its extracted contents. Each message in each mailbox is indexed once per occurrence. Overlapping exports or labels can produce duplicate results.

## 4. Build and open your local search

Return to the terminal in the **app folder**, then run the command for your system.

| Task | macOS or Linux | Windows PowerShell |
| --- | --- | --- |
| Build and open | `python3 search.py start` | `py -3 search.py start` |
| Reopen an existing index | `python3 search.py serve` | `py -3 search.py serve` |
| Build without opening a browser | `python3 search.py index` | `py -3 search.py index` |

The first build can take a while. The terminal prints progress every 1,000 messages. When it finishes, check the message count, pick a mailbox and search for something you expect to find. The browser shows **Private archive** when it is reading your own mail.

- Search for `train ticket` to require both words, or `"train ticket"` to match the phrase. Search covers subjects, senders, recipients, Gmail labels, body text and attachment filenames. It does not read the text inside attachments.
- Filter by mailbox, sender, inclusive UTC dates or attachments. **Receipts & invoices** looks for common phrases and can miss some transactions. **Clear filters** resets the search.
- Choose a result to read plain text, save an email as `.eml` or download an attachment. HTML mail is converted to text. Encrypted or unusual email formats may not display completely. Messages with no usable date appear as undated.
- Leave the staged files in place. The app checks the original message against its saved checksum before returning a download. A download from a large compressed ZIP may take time.

## Update, relocate or remove the archive

Stop the server before changing files. To refresh, stage the mailboxes you want to keep and run **start** again. The app builds a replacement index from everything in the inbox. A failed build leaves the previous index in place. Keep enough free space for the sources, existing index and new index during a rebuild.

To use a different private folder, add `--data "/path/to/private-folder"` to every setup, start, index and serve command. This folder contains the inbox and database. Keep it outside the app directory and shared or cloud-synced folders.

To remove the search index, stop the server, close the browser tab and remove only `TakeoutSearch/mail.sqlite3`. Preserve your ZIPs, MBOX files and backups. A forced shutdown may leave a partial index in a `build-` folder inside the data directory. Treat it as private too.

## Privacy and support

- The app listens on `127.0.0.1` and uses a random key for each session. It has no analytics or cloud service. Keep the terminal link to yourself. Avoid port forwarding and shared computers.
- The index contains readable email text and local file paths. It is **not encrypted** by the app. Keep the index, source mail and downloaded attachments on a private computer. Treat unfamiliar attachments with caution.
- Share the public app download, never your data folder. To ask for help, reproduce the issue with **demo** if possible. Share your operating system, Python version and a redacted error. Leave out email addresses, private paths, launch links, screenshots of real mail and archive files.

## Troubleshooting

| Symptom | What to try |
| --- | --- |
| Python command missing | Reopen your terminal after installing Python. Check `python3 --version` or `py -3 --version`. On Windows, `python` may work in place of `py -3`. |
| Cannot open search.py | Change to the extracted folder containing `search.py`. |
| No messages found while indexing | Run **setup** and check the printed inbox path. Use complete ZIP files or extracted Gmail MBOX files. For TGZ, extract it yourself and stage the MBOX files. |
| Damaged ZIP or invalid MBOX | Wait for the download to finish, check every part and try extracting each part separately. Start with one mailbox. Keep the originals. |
| SQLite reports missing FTS5 | Use a Python build that includes SQLite FTS5, such as a current installer from python.org for macOS or Windows. |
| Port in use or browser fails to open | Add `--port 0 --no-open` to **demo**, **start** or **serve**. Paste the full new link in the browser on this computer. |
| Old link stopped working | Use the current terminal link. If the server has stopped, run **serve** again. |
| Attachment unavailable | Restore the same source file in the same location or rebuild. Some malformed or multipart attachments require opening the saved email in a mail client. |

## Development

Run `python3 -B -m unittest -v` or `py -3 -B -m unittest -v` in the app folder. Tests use generated mail, temporary directories and a loopback server. The repository ignores unlisted files by default to help prevent accidental commits of mail or indexes.

[MIT license](LICENSE) · Independent project, unaffiliated with Google.
