"""A site that answers as s6y.io does, from a table: the tests ask nothing of
the real one."""

import json
import urllib.parse

import pytest

from s6y import Client

REPORT = "/c/cvs/10-K-20260210/cvs-20251231.htm"
LINK = "https://s6y.io/c/cvs/10-K-20260210/cvs-20251231.htm#a=663y,m,2azyyv"

COMPANIES = {
    "query": "cvs",
    "companies": [
        {
            "name": "CVS Health Corp",
            "tickers": ["CVS"],
            "cik": 64803,
            "path": "/c/cvs/",
            "filings": "/c/cvs/filings.json",
        }
    ],
}
FILINGS = {
    "company": "CVS Health Corp",
    "cik": 64803,
    "tickers": ["CVS"],
    "path": "/c/cvs/",
    "forms": ["10-K", "8-K"],
    "filings": [
        {
            "form": "10-K",
            "filed": "2026-02-10",
            "says": "Annual Report for period ending Dec 31, 2025",
            "accession": "0000064803-26-000010",
            "path": "/c/cvs/10-K-20260210/list",
            "documents": "/c/cvs/10-K-20260210/documents.json",
        }
    ],
    "more": 29,
}
DOCUMENTS = {
    "company": "CVS Health Corp",
    "form": "10-K",
    "filed": "2026-02-10",
    "accession": "0000064803-26-000010",
    "path": "/c/cvs/10-K-20260210/list",
    "documents": [
        {
            "name": "exhibit211-2025.htm",
            "type": "EX-21.1",
            "what": "Subsidiaries",
            "main": False,
            "path": "/c/cvs/10-K-20260210/exhibit211-2025.htm",
            "text": "/c/cvs/10-K-20260210/exhibit211-2025.htm.md",
        },
        {
            "name": "cvs-20251231.htm",
            "type": "10-K",
            "what": "Annual Report",
            "main": True,
            "path": REPORT,
            "text": f"{REPORT}.md",
        },
    ],
}


class Site:
    def __init__(self):
        self.asked: list[str] = []

    def __call__(self, address: str) -> tuple[int, str, bytes]:
        self.asked.append(address)
        parsed = urllib.parse.urlsplit(address)
        query = urllib.parse.parse_qs(parsed.query)
        path = parsed.path

        def data(answer, status=200):
            return status, "application/json", json.dumps(answer).encode()

        if path == "/find":
            return data(COMPANIES if "cvs" in query["q"][0] else {"query": "x", "companies": []})
        if path == "/c/cvs/filings.json":
            return data(FILINGS)
        if path == "/c/cvs/10-K-20260210/documents.json":
            return data(DOCUMENTS)
        if path == f"{REPORT}.md":
            said = f"# Item {query['item'][0]}\n" if "item" in query else "# Outline\n"
            return 200, "text/markdown; charset=utf-8", said.encode()
        if path == "/quote":
            quotes = [
                {
                    "quote": q,
                    "found": "revenues" in q,
                    **({"occurrences": 1} if "revenues" in q else {}),
                }
                for q in query["q"]
            ]
            found = all(q["found"] for q in quotes)
            link = LINK + ("," + urllib.parse.quote(query["n"][0]) if "n" in query else "")
            return data(
                {
                    "document": f"https://s6y.io{query['path'][0]}",
                    "found": found,
                    "link": link if any(q["found"] for q in quotes) else None,
                    "quotes": quotes,
                    "text": f"https://s6y.io{query['path'][0]}.md",
                }
            )
        if path.endswith(".md"):
            return 404, "text/plain; charset=utf-8", b"No such document.\n"
        return data({"detail": "No company matches that."}, 404)


@pytest.fixture
def site() -> Site:
    return Site()


@pytest.fixture
def client(site) -> Client:
    return Client("https://s6y.io", fetch=site)
