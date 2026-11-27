"""The addresses s6y.io answers for programs, as methods.

Everything here is a request to the site and nothing is worked out locally: a
quotation is checked by the site against the filing as it serves it, and the
link it answers with is the site's. https://s6y.io/llms.txt and
https://s6y.io/openapi.json describe the same addresses.

Python's standard library only.
"""

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterable
from typing import Any

SITE = "https://s6y.io"
USER_AGENT = "s6y-cli/0.1 (+https://s6y.io/llms.txt)"
TIMEOUT = 60.0
_ACCESSION = re.compile(r"^\d{10}-\d{2}-\d{6}$")


class S6yError(Exception):
    """The site could not answer: what it said, and the HTTP status (0 if it
    could not be reached at all)."""

    def __init__(self, detail: str, status: int = 0):
        super().__init__(detail)
        self.detail = detail
        self.status = status


def _fetch(address: str) -> tuple[int, str, bytes]:
    request = urllib.request.Request(address, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return response.status, response.headers.get("Content-Type", ""), response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.headers.get("Content-Type", ""), error.read()
    except (urllib.error.URLError, TimeoutError) as error:
        raise S6yError(f"s6y could not be reached: {error}") from error


class Client:
    """`site` is where s6y is (the S6Y_SITE variable, else https://s6y.io).
    `fetch` makes a request and gives (status, content type, body): the tests
    give one of their own."""

    def __init__(
        self,
        site: str | None = None,
        fetch: Callable[[str], tuple[int, str, bytes]] = _fetch,
    ):
        self.site = (site or os.environ.get("S6Y_SITE") or SITE).rstrip("/")
        self._fetch = fetch

    # Addresses

    def path(self, where: str) -> str:
        """A page's path on the site, from a path or a whole address."""
        where = where.strip()
        if where.startswith(self.site):
            where = where[len(self.site) :]
        elif "://" in where:
            where = "/" + where.split("://", 1)[1].split("/", 1)[-1]
        return where.split("#", 1)[0] if where.startswith("/") else f"/{where}"

    def url(self, where: str) -> str:
        """The whole address of a path on the site."""
        return where if "://" in where else f"{self.site}{self.path(where)}"

    def company_path(self, company: str) -> str:
        """Where a company is: from a ticker, an SEC number, or its path."""
        company = company.strip()
        if company.startswith("/") or "://" in company:
            return "/".join(self.path(company).split("/")[:3]) + "/"
        return f"/c/{urllib.parse.quote(company.lower(), safe='')}/"

    def filing_path(self, company: str, filing: str = "") -> str:
        """Where a filing's folder is: from a company and the filing's name
        ("10-K-20260210", or an accession number), or from any path inside it."""
        if not filing:
            parts = self.path(company).split("/")
            if len(parts) < 4 or parts[1] != "c" or not parts[3]:
                raise S6yError(f"{company!r} does not name a filing")
            return "/".join(parts[:4]) + "/"
        name = filing if _ACCESSION.match(filing) else filing.upper().replace(" ", "_")
        return f"{self.company_path(company)}{urllib.parse.quote(name, safe='')}/"

    # Requests

    def _get(self, path: str, query: Iterable[tuple[str, Any]] = ()) -> tuple[str, bytes]:
        given = [(name, str(value)) for name, value in query if value not in (None, "")]
        address = self.url(path) + ("?" + urllib.parse.urlencode(given) if given else "")
        status, kind, body = self._fetch(address)
        if status >= 400:
            raise S6yError(_said(kind, body) or f"s6y answered {status}", status)
        return kind, body

    def _json(self, path: str, query: Iterable[tuple[str, Any]] = ()) -> dict[str, Any]:
        kind, body = self._get(path, query)
        try:
            return json.loads(body)
        except ValueError as error:
            raise S6yError(f"s6y did not answer in JSON at {path} ({kind})") from error

    def find(self, name: str) -> list[dict[str, Any]]:
        """Companies and other filers by name, ticker symbol or SEC number,
        the best match first. Each has `name`, `tickers`, `cik`, `path`."""
        return self._json("/find", [("q", name)])["companies"]

    def filings(self, company: str, form: str | None = None, limit: int = 20) -> dict[str, Any]:
        """A company's filings, newest first: `company`, `forms` (every form it
        has filed on) and `filings`, each with `form`, `filed`, `says` (what it
        reports, where known) and `path`."""
        path = f"{self.company_path(company)}filings.json"
        return self._json(path, [("form", form), ("limit", limit)])

    def documents(self, company: str, filing: str = "") -> dict[str, Any]:
        """A filing's documents: each with `name`, `type`, `what` (in words),
        `main`, `path` and `text` (its text version, or None)."""
        return self._json(f"{self.filing_path(company, filing)}documents.json")

    def main_document(self, company: str, filing: str = "") -> dict[str, Any]:
        """The filing's main document, or its first if none is marked."""
        found = self.documents(company, filing)["documents"]
        if not found:
            raise S6yError("That filing lists no documents to read", 404)
        return next((document for document in found if document["main"]), found[0])

    def read(self, document: str, part: str | int | None = None, item: str | None = None) -> str:
        """A document as Markdown. A long one is answered with an outline of
        its parts; `part` (a number, or "all") and `item` (of an annual report:
        "1A", "7") ask for one."""
        path = self.path(document)
        path = path if path.endswith(".md") else f"{path}.md"
        return self._get(path, [("part", part), ("item", item)])[1].decode("utf-8", "replace")

    def quote(
        self, document: str, quotes: Iterable[str], notes: Iterable[str] = ()
    ) -> dict[str, Any]:
        """Whether a document has each quotation word for word, and the `link`
        that opens it at them, highlighted. `found` is true only if it has
        every one; each of `quotes` says whether it was found and how often."""
        path = self.path(document).removesuffix(".md")
        notes = list(notes)
        query: list[tuple[str, Any]] = [("path", path)]
        for at, words in enumerate(quotes):
            query.append(("q", words))
            if at < len(notes) and notes[at]:
                query.append(("n", notes[at]))
        return self._json("/quote", query)


def _said(kind: str, body: bytes) -> str:
    """What an error's body says, whichever way the site said it."""
    text = body.decode("utf-8", "replace").strip()
    if "json" in kind:
        try:
            return str(json.loads(text).get("detail", "")).strip()
        except (ValueError, AttributeError):
            return ""
    return text if "text/plain" in kind or "markdown" in kind else ""
