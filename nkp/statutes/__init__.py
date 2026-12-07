"""Statute text from the official files of the Nepal Law Commission (lawcommission.gov.np).

The rule: the app only ever shows text exactly as it is in those official PDFs. The PDFs' hidden text layer is
garbled (wrong glyph mapping), so it is used only to find where a section sits on a page; what the reader sees is
an image of that part of the official page, with the source link, the date the file was put on the site and its
amendment list. When a law or section can't be found, the answer is "information unavailable", never a guess.

  store.py   its own database, data/statutes.sqlite3 (nkp.sqlite3 is never touched), and the PDFs in data/statutes/pdf
  scrape.py  finds every law on the site and downloads it (a background job: python -m nkp.statutes.scrape)
  parse.py   finds where each numbered section (दफा / धारा / नियम) starts in a PDF
  match.py   links a case's cited section ("प्रमाण ऐन, 2031 — दफा 23(7)") to a file and section, with uncertain flags
"""
