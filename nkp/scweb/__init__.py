"""Judgements from the Supreme Court's own website (supremecourt.gov.np): a second source beside nkp.gov.np.

Everything here lives in data/scweb.sqlite3 and data/scweb/, never in nkp.sqlite3, so it can run while the app or
another task is using the main database. The court's PDFs are the authority: text read from them by OCR is for search only.
"""
