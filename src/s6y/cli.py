"""The `s6y` command: find a filing, read it, and link to a passage in it.

    s6y find "cvs health"
    s6y filings cvs --form 10-K
    s6y documents cvs 10-K
    s6y read cvs 10-K --item 7
    s6y quote cvs 10-K "Total revenues increased"
    s6y mcp

A filing is named as the site names it ("10-K-20260210"), by its accession
number, or by a form alone ("10-K"), which means the company's newest on that
form. A document is the filing's main one unless --file names another. In
place of a company and a filing, any of these takes an address or a path from
the site.
"""

import argparse
import json
import re
import sys
from typing import Any

from s6y import __version__
from s6y.client import Client, S6yError

_DATED = re.compile(r"-\d{8}(-\d+)?$")
_ACCESSION = re.compile(r"^\d{10}-\d{2}-\d{6}$")


def filing_of(client: Client, company: str, filing: str | None) -> str:
    """The path of the filing's folder, from what was typed."""
    if "/" in company:  # an address or a path from the site
        return client.filing_path(company)
    if not filing:
        raise S6yError("Name a filing too: a form (10-K), or a filing as the site names it")
    if _DATED.search(filing) or _ACCESSION.match(filing):
        return client.filing_path(company, filing)
    newest = client.filings(company, form=filing, limit=1)["filings"]
    if not newest:
        raise S6yError(f"No {filing} is on record for {company}", 404)
    return client.filing_path(newest[0]["path"])


def document_of(client: Client, args: argparse.Namespace) -> str:
    """The path of the document meant: one named whole, --file, or the main one."""
    if "/" in args.company:
        path = client.path(args.company).removesuffix(".md")
        parts = path.strip("/").split("/")
        if len(parts) >= 4 and parts[3] != "list":
            return path
    folder = filing_of(client, args.company, getattr(args, "filing", None))
    if args.file:
        return f"{folder}{args.file}"
    return client.main_document(folder)["path"]


def table(rows: list[list[str]]) -> str:
    widths = [max(len(row[at]) for row in rows) for at in range(len(rows[0]) - 1)]
    return "\n".join(
        "  ".join([*(cell.ljust(width) for cell, width in zip(row, widths, strict=False)), row[-1]])
        for row in rows
    )


def find(client: Client, args: argparse.Namespace) -> Any:
    found = client.find(" ".join(args.name))
    if not args.json:
        if not found:
            raise S6yError("No company was found by that name", 404)
        rows = [[c["path"], ", ".join(c["tickers"]) or "-", c["name"]] for c in found]
        print(table(rows))
    return found


def filings(client: Client, args: argparse.Namespace) -> Any:
    found = client.filings(args.company, form=args.form, limit=args.limit)
    if not args.json:
        print(f"{found['company']}  {client.url(found['path'])}")
        rows = [
            [f["filed"] or "", f["form"], f["path"].split("/")[3], f["says"] or ""]
            for f in found["filings"]
        ]
        print(table(rows) if rows else "No filings like that.")
        if found["more"]:
            print(f"... and {found['more']:,} more (--limit, up to 100)")
        if not args.form:
            print("Forms: " + ", ".join(found["forms"]))
    return found


def documents(client: Client, args: argparse.Namespace) -> Any:
    found = client.documents(filing_of(client, args.company, args.filing))
    if not args.json:
        print(f"{found['company']}  {found['form']}  filed {found['filed']}")
        print(client.url(found["path"]))
        rows = [
            ["*" if d["main"] else " ", d["type"], d["name"], d["what"]] for d in found["documents"]
        ]
        print(table(rows) if rows else "No documents to read.")
    return found


def read(client: Client, args: argparse.Namespace) -> Any:
    path = document_of(client, args)
    text = client.read(path, part=args.part, item=args.item)
    if args.json:
        return {"document": client.url(path), "text": text}
    sys.stdout.write(text if text.endswith("\n") else text + "\n")
    return None


def quote(client: Client, args: argparse.Namespace) -> Any:
    path = document_of(client, args)
    check = client.quote(path, args.words, args.note or [])
    if not args.json:
        for each in check["quotes"]:
            times = each.get("occurrences", 0)
            how = "not in the document" if not each["found"] else "found"
            if times > 1:
                how = f"found {times} times: the link goes to the first, so quote more"
            print(f"{how}: “{each['quote']}”")
        print(check["link"] or "No link: nothing quoted is in the document word for word.")
    if not check["found"]:
        raise SystemExit(json.dumps(check, indent=2) + "\n" if args.json else 1)
    return check


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="s6y",
        description="Find SEC filings on s6y.io, read them as text, and link to a passage.",
    )
    parser.add_argument("--version", action="version", version=f"s6y {__version__}")
    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument("--json", action="store_true", help="print the site's answer as JSON")
    shared.add_argument("--site", help="where s6y is (default: $S6Y_SITE, else https://s6y.io)")
    commands = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    one = commands.add_parser("find", parents=[shared], help="companies by name, ticker or CIK")
    one.add_argument("name", nargs="+")
    one.set_defaults(run=find)

    one = commands.add_parser("filings", parents=[shared], help="a company's filings, newest first")
    one.add_argument("company", help="a ticker, an SEC number (CIK), or the company's address")
    one.add_argument("--form", help="only this form: 10-K, 8-K, 4, DEF 14A")
    one.add_argument("--limit", type=int, default=20, help="how many, up to 100 (default 20)")
    one.set_defaults(run=filings)

    def filing(one: argparse.ArgumentParser, with_file: bool) -> None:
        one.add_argument("company", help="a ticker or CIK, or the address of a filing or document")
        one.add_argument(
            "filing", nargs="?", help="10-K-20260210, an accession number, or a form (the newest)"
        )
        if with_file:
            one.add_argument("--file", help="a document other than the main one, by file name")

    one = commands.add_parser("documents", parents=[shared], help="the documents of a filing")
    filing(one, with_file=False)
    one.set_defaults(run=documents)

    one = commands.add_parser("read", parents=[shared], help="a document as text (Markdown)")
    filing(one, with_file=True)
    one.add_argument("--item", help="an item of an annual report: 1, 1A, 7, 8")
    one.add_argument("--part", help='a part of a long document (1, 2, ...) or "all"')
    one.set_defaults(run=read)

    one = commands.add_parser(
        "quote", parents=[shared], help="check a quotation and get the link that opens it"
    )
    one.add_argument("company", help="a ticker or CIK, or the address of a filing or document")
    one.add_argument("filing", help="the filing, as for `read`; with an address, the first words")
    one.add_argument(
        "words", nargs="*", help="the document's exact words; several to quote several"
    )
    one.add_argument("--file", help="a document other than the main one, by file name")
    one.add_argument("--note", action="append", help="a note beside a quotation, in their order")
    one.set_defaults(run=quote)

    one = commands.add_parser("mcp", help="run as an MCP server for an AI assistant (stdio)")
    one.add_argument("--site", help="where s6y is (default: $S6Y_SITE, else https://s6y.io)")
    one.set_defaults(run=None)

    args = parser.parse_args(arguments)
    if args.command == "mcp":
        from s6y.mcp_server import run

        return run(args.site)
    if args.command == "quote" and "/" in args.company:
        # An address names the document: what follows is all words to quote.
        args.words, args.filing = [args.filing, *args.words], None
    if args.command == "quote" and not args.words:
        parser.error("quote: give the words to look for")
    try:
        answer = args.run(Client(args.site), args)
    except S6yError as error:
        print(f"s6y: {error.detail}", file=sys.stderr)
        return 1
    if args.json and answer is not None:
        print(json.dumps(answer, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
