import json

import pytest
from conftest import LINK, REPORT

from s6y import cli


@pytest.fixture
def run(site, monkeypatch, capsys):
    monkeypatch.setattr(
        cli, "Client", lambda where=None: __import__("s6y").Client(where, fetch=site)
    )

    def run(*arguments):
        status = cli.main(list(arguments))
        said = capsys.readouterr()
        return status, said.out, said.err

    return run


def test_find_filings_and_documents_are_listed(run):
    assert run("find", "cvs", "health") == (0, "/c/cvs/  CVS  CVS Health Corp\n", "")
    status, out, _ = run("filings", "cvs")
    assert status == 0 and "2026-02-10  10-K  10-K-20260210  Annual Report" in out
    assert "... and 29 more" in out and "Forms: 10-K, 8-K" in out
    status, out, _ = run("documents", "cvs", "10-K-20260210")
    assert "*  10-K     cvs-20251231.htm     Annual Report" in out
    assert "   EX-21.1  exhibit211-2025.htm  Subsidiaries" in out


def test_a_form_alone_means_the_newest_filing_on_it(run, site):
    status, out, _ = run("read", "cvs", "10-K", "--item", "7")
    assert (status, out) == (0, "# Item 7\n")
    assert site.asked[0] == "https://s6y.io/c/cvs/filings.json?form=10-K&limit=1"
    # Another document of the filing, by its file's name.
    status, _, err = run("read", "cvs", "10-K-20260210", "--file", "other.htm")
    assert status == 1 and err == "s6y: No such document.\n"


def test_an_address_stands_for_a_company_and_a_filing(run):
    assert run("read", f"https://s6y.io{REPORT}")[1] == "# Outline\n"
    assert run("read", "/c/cvs/10-K-20260210/list")[1] == "# Outline\n"
    status, out, _ = run("quote", f"https://s6y.io{REPORT}", "Total revenues increased")
    assert status == 0 and out.endswith(LINK + "\n")


def test_a_quotation_is_checked_and_its_link_given(run):
    status, out, _ = run("quote", "cvs", "10-K", "Total revenues increased", "--note", "up")
    assert status == 0
    assert out == f"found: “Total revenues increased”\n{LINK},up\n"
    # Words the document doesn't have: no link, and a status a script can test.
    with pytest.raises(SystemExit) as stopped:
        run("quote", "cvs", "10-K", "something else entirely")
    assert stopped.value.code == 1


def test_json_is_the_sites_answer(run):
    status, out, _ = run("quote", "cvs", "10-K", "Total revenues increased", "--json")
    assert status == 0 and json.loads(out)["link"] == LINK
    assert json.loads(run("find", "nothing", "--json")[1]) == []
    assert run("find", "nothing") == (1, "", "s6y: No company was found by that name\n")
    assert json.loads(run("read", "cvs", "10-K", "--json")[1])["text"] == "# Outline\n"
