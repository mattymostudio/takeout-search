"use strict";

const $ = id => document.getElementById(id);
const fmt = n => n.toLocaleString();
const boxes = new Map();
let key = location.hash.slice(1);
try {
  if (key) sessionStorage.setItem("key", key);
  else key = sessionStorage.getItem("key");
  if (key) history.replaceState(null, "", "/");
} catch { /* Storage disabled. Keep the link fragment in this tab. */ }

const element = (tag, text, cls) => {
  const node = document.createElement(tag);
  node.textContent = text;
  if (cls) node.className = cls;
  return node;
};
let offset = 0, limit = 40, request = 0, selection = 0;
const empty = $("detail").firstElementChild.cloneNode(true);

async function api(route, body = {}) {
  if (!key) throw Error("Open the full private link printed in the terminal.");
  const response = await fetch("/api/" + route, {
    method: "POST", headers: {"Content-Type": "application/json", "X-Archive-Key": key},
    body: JSON.stringify(body), credentials: "omit", cache: "no-store"
  });
  if (!response.ok) throw Error((await response.json()).error);
  return route === "file" ? response : response.json();
}

function fileButton(title, payload) {
  const button = element("button", title, "file");
  button.onclick = async () => {
    button.disabled = true;
    button.textContent = "Preparing download…";
    try {
      const response = await api("file", payload);
      const url = URL.createObjectURL(await response.blob());
      const link = document.createElement("a");
      link.download = decodeURIComponent(response.headers.get("Content-Disposition").split("''")[1]);
      link.href = url;
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 60000);
    } catch (e) { $("summary").textContent = e.message; }
    finally { button.disabled = false; button.textContent = title; }
  };
  return button;
}

async function openMessage(id, button) {
  const serial = ++selection, detail = $("detail");
  for (const item of $("results").children) item.removeAttribute("aria-current");
  button.setAttribute("aria-current", "true");
  detail.textContent = "Opening…";
  try {
    const mail = await api("message", {id});
    if (serial !== selection) return;
    const files = element("div", "", "files");
    files.append(fileButton("Save email (.eml)", {id}));
    for (const file of mail.files) files.append(fileButton(file.name, {id, part: file.part}));
    detail.replaceChildren(
      element("div", boxes.get(mail.box) + "  ·  " + (mail.day || "Undated"), "meta"),
      element("h2", mail.subject || "(No subject)"),
      element("p", "From  " + (mail.sender || "Unknown")),
      element("p", "To / Cc  " + (mail.recipients || "Unknown")),
      element("p", mail.labels || "", "meta"), files,
      element("div", mail.body || "No readable text. Save the email to inspect it.", "body")
    );
    detail.scrollTop = 0;
    if (matchMedia("(max-width: 760px)").matches) detail.scrollIntoView({block: "start"});
  } catch (e) { if (serial === selection) detail.textContent = e.message; }
}

async function run(start = 0) {
  const serial = ++request;
  ++selection;
  $("summary").textContent = "Searching…";
  $("prev").disabled = $("next").disabled = true;
  $("page").textContent = "";
  $("results").replaceChildren();
  $("detail").replaceChildren(empty.cloneNode(true));
  const params = {offset: start, receipts: $("receipts").checked, attached: $("attached").checked};
  for (const id of ["q", "sender", "box", "after", "before"]) params[id] = $(id).value;
  try {
    const data = await api("search", params);
    if (serial !== request) return;
    offset = data.offset;
    const total = data.total;
    $("summary").textContent = fmt(total) + (total === 1 ? " message" : " messages");
    for (const row of data.results) {
      const item = element("button", "", "result");
      const meta = [boxes.get(row.box), row.day || "Undated"];
      if (row.has_file) meta.push("Attachment");
      item.append(element("span", meta.join(" · "), "meta"),
        element("strong", row.subject || "(No subject)"),
        element("span", row.sender || "Unknown sender", "sender"),
        element("span", row.snippet, "snippet"));
      item.onclick = () => openMessage(row.id, item);
      $("results").append(item);
    }
    if (!total) $("results").append(element("p", "No matches. Try fewer words or clear the filters.", "notice"));
    $("results").scrollTop = 0;
    $("prev").disabled = offset === 0;
    $("next").disabled = offset + limit >= total;
    $("page").textContent = total ? fmt(offset + 1) + "–" + fmt(Math.min(total, offset + limit)) + " of " + fmt(total) : "";
  } catch (e) { if (serial === request) $("summary").textContent = e.message; }
}

async function init() {
  $("search").onsubmit = event => { event.preventDefault(); run(); };
  $("search").onreset = () => setTimeout(() => { $("q").focus(); run(); }, 0);
  $("prev").onclick = () => run(Math.max(0, offset - limit));
  $("next").onclick = () => run(offset + limit);
  for (const id of ["box", "attached", "receipts"]) $(id).onchange = () => run();
  try {
    const info = await api("info");
    let count = 0;
    limit = info.page;
    for (const box of info.boxes) {
      count += box.count;
      const title = box.id + " · " + box.name;
      boxes.set(box.id, title);
      $("box").add(new Option(title + " (" + fmt(box.count) + ")", box.id));
    }
    $("stats").textContent = fmt(count) + " archived " + (count === 1 ? "message" : "messages") + " on this computer";
    if (info.demo) {
      $("mode").textContent = "Demo · fictional mail";
      $("tip").textContent = 'Try "folding bicycle" with the quotes. Then filter for attachments.';
    } else $("mode").textContent = "Private archive";
    await run();
  } catch (e) { $("stats").textContent = e.message; }
}
init();
