"""Find SEC filings on s6y.io, read them as text and link to the exact passage.

    from s6y import Client

    s6y = Client()
    company = s6y.find("cvs health")[0]
    filing = s6y.filings(company["path"], form="10-K", limit=1)["filings"][0]
    main = s6y.main_document(filing["path"])
    text = s6y.read(main["path"], item="7")
    check = s6y.quote(main["path"], ["Total revenues increased"])
    check["link"]      # opens the report at that passage, highlighted

The same as a command (`s6y`, see `s6y --help`) and as an MCP server for AI
assistants (`s6y mcp`).
"""

from s6y.client import Client, S6yError

__all__ = ["Client", "S6yError"]
__version__ = "0.1.0"
