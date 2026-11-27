# Links that carry a passage

A link to a long document is not a citation: the reader lands at the top and
has to find the sentence, with no way to tell whether the document says it at
all. On [s6y.io](https://s6y.io) a link can carry the passage, and the page
opens at those words, highlighted. This is the format, so that other sites and
programs can write and read the same links. It needs nothing from a server:
what follows `#` never leaves the browser.

`src/s6y/links.py` and `js/passage-links.js` implement it, and
`examples/demo.html` shows it on a page.

## The document's text

A passage is found by counting in **the document's text with all white space
left out**.

- The text is that of the document's text nodes, in order, under whatever
  element holds the document (on s6y.io, the filing's own text and nothing of
  the page around it).
- White space is what JavaScript's `\s` matches: space, tab, the line ends,
  no-break space and the other Unicode spaces, and U+FEFF.
- Positions and lengths count UTF-16 code units, as a JavaScript string does.
  A character outside the basic plane counts as two.

Leaving white space out is what lets a link survive a change to the page's
markup: a line broken differently, a table laid out again.

## A passage

Three values:

| | |
|---|---|
| `start` | Where the passage begins in the text, counted from 0 |
| `length` | How many code units it has |
| `sum` | A checksum of those characters |

The checksum: begin with 0; for each code unit of the passage, multiply the sum
by 31, add the code unit, and keep the low 32 bits; write the result in base 36
with the digits `0-9a-z`. The passage `Totalrevenuesincreased` has the checksum
`2azyyv`.

It is not there for security. It answers one question, whether the text at a
position is still the passage that was meant, and it is short.

## In an address: `#a=`

```
https://s6y.io/c/cvs/10-K-20260210/cvs-20251231.htm#a=663y,m,2azyyv
```

After `#a=`, each passage is `start,length,sum` with `start` and `length` in
base 36. A fourth field is a **note**, percent-encoded as JavaScript's
`encodeURIComponent` writes it: a reader's remark beside the passage, shown as
theirs and never as the document's. Passages are separated by `;` and written
in the document's order:

```
#a=0,m,2azyyv,up%20on%20last%20year;1cu,14,7p98xc
```

A reader accepts at most 50 passages, a passage of at most 20,000 code units
and a note of at most 1,000 characters, and leaves out what it cannot read.

**Reading one.** If the text at `start` for `length` has the checksum, that is
the passage. If it does not, the document has changed: look for the nearest
stretch of the same length with the same checksum, and take that. If there is
none, the document no longer has the passage, and the page should say so and
highlight nothing. It must not guess.

## By the words themselves: `#q=`

```
https://s6y.io/c/cvs/10-K-20260210/cvs-20251231.htm#q=Total%20revenues%20increased
```

Anyone can write this form without the document or any program: a person by
hand, an AI assistant citing what it read. The page looks the words up and
rewrites its address to the `#a=` form, which is the one to keep.

- `&q=` adds a passage, and `&n=` a note to the passage before it:
  `#q=first%20words&n=a%20note&q=second%20words`.
- **What is forgiven:** white space, and typeset quotation marks and dashes
  typed plainly (`'` for ‘ ’ ‚ ‛ ′, `"` for “ ” „ ″, `-` for ‐ ‑ ‒ – — −).
- **Nothing else.** A paraphrase, a corrected word, or words left out with an
  ellipsis are not found, and the page says so. This is the point of the form:
  a link that quotes can only quote.
- The first place the words appear is taken, so quote enough to be the only
  place: a sentence rather than a phrase.
- A `%` that begins no escape is the document's own (`rose 7.8% to`). A `+`
  is read as a space only in an address with no `%20` in it, for the programs
  that write spaces so.

s6y.io forgives two more things that belong to its documents and are not in
these modules: a page number that a filing printed in the middle of a
paragraph, and the ` | ` its text versions put between a table's cells.

## Using the modules

Python, on a document's text:

```python
from s6y import links

passage = links.find(text, "Total revenues increased", note="up on last year")
address = page + links.encode([passage])
links.decode(address)  # the passages an address carries
links.locate(text, passage)  # where one is now, or None if it is gone
links.words(text, passage)  # its words, spaced as the document spaces them
links.quoting(["the words"])  # "#q=the%20words", without the document
```

In a page:

```js
import * as links from "./passage-links.js";

const index = links.textIndex(document.querySelector("article"));
const passages = links.decode(location.hash)
  .map((passage) => links.locate(index.text, passage))
  .filter(Boolean);
links.highlight(index, passages, "quoted");   // style with ::highlight(quoted)
links.passageOf(index, getSelection().getRangeAt(0));   // a link to a selection
```

Highlighting uses the CSS Custom Highlight API, which changes nothing in the
page, so the text a position counts in stays the text.

## What it is not

- **Not Text Fragments.** Browsers' own `#:~:text=` links also carry words. A
  passage link differs in three ways: the page itself reads it, so it works the
  same in every browser and the page can say when the words are missing; the
  `#a=` form stays short however long the passage; and a server that has the
  document can check a quotation before the link is given
  ([s6y.io/quote](https://s6y.io/llms.txt) does).
- **Not a proof.** The checksum is 32 bits. It tells a moved passage from a
  missing one in a document a person is reading; it does not stop someone who
  sets out to make two passages collide.

## Checked

The two modules give the same link for the same text and read each other's
(`tests/test_links.py` runs both). Links made by the Python module from the
text of a live s6y.io page were compared with the links the site itself gave
for the same words: identical.
