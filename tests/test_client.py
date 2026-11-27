import pytest
from conftest import LINK, REPORT

from s6y import Client, S6yError


def test_a_name_leads_to_a_documents_text_and_a_link(client, site):
    company = client.find("cvs health")[0]
    filing = client.filings(company["path"], form="10-K", limit=1)["filings"][0]
    main = client.main_document(filing["path"])
    assert main["path"] == REPORT and main["main"]
    assert client.read(main["path"], item="7") == "# Item 7\n"
    check = client.quote(main["path"], ["Total revenues increased"], ["a note"])
    assert check["found"] and check["link"] == LINK + ",a%20note"
    assert site.asked == [
        "https://s6y.io/find?q=cvs+health",
        "https://s6y.io/c/cvs/filings.json?form=10-K&limit=1",
        "https://s6y.io/c/cvs/10-K-20260210/documents.json",
        f"https://s6y.io{REPORT}.md?item=7",
        f"https://s6y.io/quote?path={REPORT.replace('/', '%2F')}"
        "&q=Total+revenues+increased&n=a+note",
    ]


def test_a_company_and_a_filing_are_named_as_the_site_names_them(client):
    assert client.company_path("CVS") == "/c/cvs/"
    assert client.company_path("https://s6y.io/c/cvs/10-K-20260210/list") == "/c/cvs/"
    assert client.filing_path("cvs", "10-k-20260210") == "/c/cvs/10-K-20260210/"
    assert client.filing_path("cvs", "def 14a-20260401") == "/c/cvs/DEF_14A-20260401/"
    assert client.filing_path("cvs", "0000064803-26-000010") == "/c/cvs/0000064803-26-000010/"
    assert client.filing_path(f"https://s6y.io{REPORT}#a=1,2,3") == "/c/cvs/10-K-20260210/"
    with pytest.raises(S6yError):
        client.filing_path("/c/cvs/")
    # An address elsewhere is read for its path; a text version is its document.
    assert client.path("http://localhost:8000/c/cvs/") == "/c/cvs/"
    assert client.url("/c/cvs/") == "https://s6y.io/c/cvs/"


def test_what_the_site_says_is_wrong_is_raised_with_its_words(client):
    with pytest.raises(S6yError) as raised:
        client.filings("nosuchco")
    assert raised.value.status == 404 and raised.value.detail == "No company matches that."
    with pytest.raises(S6yError) as raised:
        client.read("/c/cvs/10-K-20260210/other.htm")
    assert raised.value.detail == "No such document."


def test_a_site_that_cannot_be_reached_is_said_so():
    def down(address):
        raise S6yError("s6y could not be reached: refused")

    with pytest.raises(S6yError) as raised:
        Client(fetch=down).find("cvs")
    assert raised.value.status == 0


def test_the_site_can_be_another(monkeypatch):
    monkeypatch.setenv("S6Y_SITE", "http://localhost:8000/")
    assert Client().site == "http://localhost:8000"
    assert Client("https://example.test").site == "https://example.test"
