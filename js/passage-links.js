// Links that carry a passage: the format s6y.io uses to open a document at the
// words someone quoted, highlighted. docs/links.md is the specification, and
// src/s6y/links.py the same thing in Python.
//
// A passage is three numbers: where it starts in the document's text with all
// white space left out, how long it is, and a checksum of it. An address
// carries them after "#a=", or carries the words themselves after "#q=" for
// the page to look up.
//
//   import * as links from "./passage-links.js";
//
//   const index = links.textIndex(document.querySelector("article"));
//   let passages = links.decode(location.hash)                 // "#a=..."
//     .map((passage) => links.locate(index.text, passage))     // where each is now
//     .filter(Boolean);
//   if (!passages.length) {                                    // "#q=the%20words"
//     passages = links.quoted(location.hash)
//       .map((asked) => links.find(index.text, asked.words, asked.note))
//       .filter(Boolean);
//     if (passages.length) history.replaceState(null, "", links.encode(passages));
//   }
//   links.highlight(index, passages, "quoted");                // ::highlight(quoted) in CSS
//   links.rangeOf(index, passages[0])?.startContainer.parentElement.scrollIntoView();
//
// Nothing here sends anything anywhere: what follows "#" never leaves the browser.

const SPACE = /\s+/g;
const PREFIX = "#a=";
// What a reader of links accepts: so many passages to a link, so long a passage
// (in characters without white space) and so long a note.
export const MOST = 50;
export const LONGEST = 20000;
export const LONGEST_NOTE = 1000;

// `text` without white space: what positions count in.
export function squeeze(text) {
  return text.replace(SPACE, "");
}

// Typeset quotation marks and dashes as a keyboard types them. One character
// for one, so that positions stay the same.
const TYPESET = /[‘-‛′“-„″‐-—−]/g;

export function plain(text) {
  return text.replace(TYPESET, (mark) => {
    if ("‘’‚‛′".includes(mark)) return "'";
    return "“”„″".includes(mark) ? '"' : "-";
  });
}

// The checksum of a passage's characters (white space already left out): each
// UTF-16 code unit added to 31 times the sum so far, kept to 32 bits, in base 36.
export function checksum(squeezed) {
  let sum = 0;
  for (let i = 0; i < squeezed.length; i++) sum = (Math.imul(sum, 31) + squeezed.charCodeAt(i)) | 0;
  return (sum >>> 0).toString(36);
}

// Where the squeezed text has the quoted words, as a passage, or null. White
// space does not count, and plain quotation marks and dashes match typeset
// ones; nothing else is forgiven. The first place, if there are several.
export function find(squeezed, words, note = "") {
  const wanted = plain(squeeze(words));
  if (!wanted || wanted.length > LONGEST) return null;
  const start = plain(squeezed).indexOf(wanted);
  if (start < 0) return null;
  return {
    start,
    length: wanted.length,
    sum: checksum(squeezed.substr(start, wanted.length)),
    note: note.slice(0, LONGEST_NOTE),
  };
}

// The passage where it is in the squeezed text now. If the text at its
// position still has its checksum, the passage itself; if the document has
// changed, the nearest stretch of that length with that checksum; null if
// there is none, which is how a link is known to quote what the document no
// longer says.
export function locate(squeezed, passage) {
  const length = passage.length;
  if (length < 1 || length > Math.min(squeezed.length, LONGEST)) return null;
  if (checksum(squeezed.substr(passage.start, length)) === passage.sum) return passage;
  let power = 1;
  for (let i = 1; i < length; i++) power = Math.imul(power, 31);
  let sum = 0;
  for (let i = 0; i < length; i++) sum = (Math.imul(sum, 31) + squeezed.charCodeAt(i)) | 0;
  let best = -1;
  for (let at = 0; ; at++) {
    if ((sum >>> 0).toString(36) === passage.sum) {
      if (best < 0 || Math.abs(at - passage.start) < Math.abs(best - passage.start)) best = at;
    }
    if (at + length >= squeezed.length) break;
    sum = (sum - Math.imul(squeezed.charCodeAt(at), power)) | 0;
    sum = (Math.imul(sum, 31) + squeezed.charCodeAt(at + length)) | 0;
  }
  return best < 0 ? null : { ...passage, start: best };
}

// The end of an address that carries these passages: "#a=" and, for each in
// the document's order, its start, length and checksum (and its note, if it
// has one) with commas between, a semicolon between passages.
export function encode(passages) {
  const parts = [...passages]
    .sort((a, b) => a.start - b.start)
    .map((passage) => {
      const fields = [passage.start.toString(36), passage.length.toString(36), passage.sum];
      if (passage.note) fields.push(encodeURIComponent(passage.note));
      return fields.join(",");
    });
  return parts.length ? PREFIX + parts.join(";") : "";
}

// The passages an address's end carries; the address may be given whole. What
// cannot be read is left out, a mangled note dropped and its passage kept.
export function decode(hash) {
  const at = hash.indexOf(PREFIX);
  if (at < 0) return [];
  const found = [];
  for (const part of hash.slice(at + PREFIX.length).split(";").slice(0, MOST)) {
    const fields = part.split(",");
    const start = parseInt(fields[0], 36);
    const length = parseInt(fields[1], 36);
    if (!(start >= 0) || !(length > 0 && length <= LONGEST) || !fields[2]) continue;
    let note = "";
    try {
      note = decodeURIComponent(fields[3] || "").slice(0, LONGEST_NOTE);
    } catch (error) {
      /* a mangled note: keep the passage */
    }
    found.push({ start, length, sum: fields[2], note });
  }
  return found;
}

// "%20" and the like as the characters they stand for. A "%" that stands for
// nothing is the document's own ("rose 7.8% to"), and is left as typed.
function unescaped(raw) {
  return raw.replace(/(?:%[0-9a-f]{2})+/gi, (run) => {
    try {
      return decodeURIComponent(run);
    } catch (error) {
      return run;
    }
  });
}

// What an address that quotes asks for: "#q=the%20words", "&q=" for each more
// passage, "&n=" for a note to the one before. As [{words, note}], for `find`.
// Some programs write a space as "+": such an address has no "%20" in it.
export function quoted(hash) {
  const at = hash.indexOf("#q=");
  if (at < 0) return [];
  const asked = [];
  for (const part of hash.slice(at + 1).split("&")) {
    const last = asked[asked.length - 1];
    if (part.startsWith("q=")) asked.push({ words: part.slice(2), note: null });
    else if (!last) continue;
    else if (part.startsWith("n=") && last.note === null) last.note = part.slice(2);
    else if (last.note === null) last.words += "&" + part; // an "&" in the words themselves
    else last.note += "&" + part;
  }
  const plus = !/%20|\s/.test(hash);
  const spaced = (text) => unescaped(plus ? text.replace(/\+/g, " ") : text);
  return asked.slice(0, MOST).map((one) => ({
    words: spaced(one.words),
    note: spaced(one.note || "").trim().slice(0, LONGEST_NOTE),
  }));
}

// In a page

// The text of everything under `root` without white space, and where each text
// node starts in it. Make it again if the page's text changes.
export function textIndex(root) {
  const walker = root.ownerDocument.createTreeWalker(root, 4 /* NodeFilter.SHOW_TEXT */);
  const nodes = [];
  const starts = [];
  const parts = [];
  let total = 0;
  let node;
  while ((node = walker.nextNode())) {
    const text = node.data.replace(SPACE, "");
    if (!text) continue;
    nodes.push(node);
    starts.push(total);
    parts.push(text);
    total += text.length;
  }
  return { root, nodes, starts, text: parts.join("") };
}

// The text node and offset holding the character at `at` in the squeezed text.
function place(index, at) {
  let low = 0;
  let high = index.starts.length - 1;
  while (low < high) {
    const middle = (low + high + 1) >> 1;
    if (index.starts[middle] <= at) low = middle;
    else high = middle - 1;
  }
  const node = index.nodes[low];
  let remaining = at - index.starts[low];
  for (let i = 0; i < node.data.length; i++) {
    if (/\s/.test(node.data[i])) continue;
    if (remaining === 0) return { node, offset: i };
    remaining--;
  }
  return { node, offset: node.data.length };
}

// A passage as a Range of the page, or null if it lies outside the text.
export function rangeOf(index, passage) {
  if (passage.length < 1 || passage.start + passage.length > index.text.length) return null;
  const first = place(index, passage.start);
  const last = place(index, passage.start + passage.length - 1);
  const range = index.root.ownerDocument.createRange();
  range.setStart(first.node, first.offset);
  range.setEnd(last.node, last.offset + 1);
  return range;
}

// The passage a selection (or any Range) of the page covers, for a link to it.
export function passageOf(index, range, note = "") {
  const before = index.root.ownerDocument.createRange();
  before.setStart(index.root, 0);
  before.setEnd(range.startContainer, range.startOffset);
  const start = before.toString().replace(SPACE, "").length;
  const length = range.toString().replace(SPACE, "").length;
  if (length < 1 || length > LONGEST) return null;
  return { start, length, sum: checksum(index.text.substr(start, length)), note };
}

// Mark the passages with the CSS Custom Highlight API, which changes nothing
// in the page: style them with ::highlight(name). False where a browser lacks it.
export function highlight(index, passages, name = "passage") {
  const view = index.root.ownerDocument.defaultView;
  if (!view || !view.Highlight || !view.CSS || !view.CSS.highlights) return false;
  const marked = new view.Highlight();
  for (const passage of passages) {
    const range = rangeOf(index, passage);
    if (range) marked.add(range);
  }
  view.CSS.highlights.set(name, marked);
  return true;
}
