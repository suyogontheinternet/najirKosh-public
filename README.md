# NajirKosh

**NajirKosh** (नजिरकोश) is a free app that turns the Supreme Court of Nepal's published judgements into a
searchable, interactive map. It reads the judgements published in **Nepal Kanoon Patrika** (ने.का.प.) on
<https://nkp.gov.np/> and shows each one as a dot on a graph, joined to the cases it cites and the cases that
cite it. It runs on your own computer and works offline once the judgements are downloaded.

It is built for law students and legal researchers. The full collection is about 10,550 judgements, from
2015 to 2082 BS, mostly in Nepali with some English.

**The judgements are not included here.** The app downloads them from nkp.gov.np to your computer, as
described below.

## What it is useful for

- **Find the leading precedents on a topic.** Search "जबरजस्ती करणी", "jabarjasti karani" or "rape" and
  the most-cited cases on that topic are ranked first.
- **Open any case by its decision number** in any format: `10007`, `१०००७`, `नि.नं. १०००७`, or a full
  citation like `ने.का.प. २०७५ अंक ५ नि.नं. १०००७`.
- **Read a case quickly:** parties, judges, the main principle (ratio), the laws it relies on and exactly
  where they are cited, and which later cases quote it.
- **Follow the chain of precedent:** see what a case cites and what cites it, and step through them.
- **Explore by judge, Act, section or institution,** or group cases by type, bench, outcome or year.
  Benches use nkp.gov.np's own 11 इजलास types (संयुक्त इजलास, पूर्ण इजलास, विशेष इजलास and the rest), and the
  case type combines the site's मुद्दाको किसिम with the route to court, such as "कर्तव्य ज्यान · पुनरावेदन".
- **See a busy case clearly.** Focus view groups its connections into fixed wedges (judges above, laws to
  the right, citations below, institutions to the left), shows the most important few in each and offers
  "+N more" for the rest.
- **Copy links for NotebookLM.** In a cluster's panel, **Copy links** opens a checklist of its cases (all
  ticked) and copies the nkp.gov.np link of each one you keep, ready to paste as sources.
- **Adjust the text size** with the **Aa** button in the header (or Ctrl + / Ctrl − / Ctrl 0), including
  the labels on the graph.
- **Copy a citation,** or a case's principle with its citation.

**Judgement text is meant to appear exactly as nkp.gov.np publishes it.** Where NajirKosh uses a tidied-up
spelling to make search work, that version is used for search only, and wording it can't match to the
original page is marked. The labels it adds (case type, topics, outcome) are worked out by rules and can be
wrong, so always check the original judgement; each downloaded case links to it.

## Screenshots

Taken with the full collection downloaded; with fewer judgements, what you see will differ.

**Search a topic.** The most relied-on precedents are listed first and drawn on the graph.

![Search a topic](docs/screenshots/free/search.webp)

**Read a case.** Tags, parties and the ratio decidendi, with copy buttons.

![A case's details panel](docs/screenshots/free/case-panel.webp)

**Focus view.** One case with its judges, laws, institutions and citations around it.

![Focus view of one case](docs/screenshots/free/focus.webp)

**An Act's page.** Its most-litigated sections and the most-cited precedents in those cases. Judges and institutions have pages too.

![The page for one Act](docs/screenshots/free/act-page.webp)

**Group by.** Cases clustered by bench, with a table describing each cluster.

![Cases grouped by bench](docs/screenshots/free/clusters.webp)

**Dark theme.**

![The dark theme](docs/screenshots/free/dark.webp)

## Set it up on Windows

You need a Windows PC and an internet connection for the first setup and for downloading judgements.

1. **Install Python.** Download it from <https://www.python.org/downloads/> and run the installer. If the
   first screen offers **"Add python.exe to PATH"**, tick it, then click **Install Now**. NajirKosh needs
   Python 3.8 or newer (it is tested on 3.8).
2. **Download NajirKosh.** On the GitHub page, click **Code → Download ZIP**, then right-click the ZIP and
   choose **Extract All**. Put the folder somewhere easy, such as `Downloads\najirKosh`. (If you use Git:
   `git clone https://github.com/suyogontheinternet/najirKosh-public.git`.)
3. **Start it.** Open the folder and double-click **`run.bat`**. A black window opens. The first time, it
   sets up Python's add-ons (a minute or two) and downloads the newest 200 judgements (about 10 minutes or
   more). When it is ready, your browser opens at <http://127.0.0.1:5000> by itself.
4. **Download more judgements (optional).** NajirKosh fetches them from nkp.gov.np slowly and politely,
   about one page a second. Close NajirKosh first, then right-click an empty spot in the folder, choose
   **Open in Terminal**, and run one of these:

   ```powershell
   .\scrape.bat --sample 1000
   ```

   ```powershell
   .\scrape.bat --all
   ```

   `--sample 1000` brings the collection up to the newest 1,000. `--all` gets the whole archive, about
   11,000 judgements, in roughly 4–6 hours. After it, this fetches the older landmark cases that your
   judgements cite at least twice:

   ```powershell
   .\scrape.bat --cited-precedents 2
   ```

   You can stop a download with Ctrl + C and run the same command later; it carries on where it stopped.
   When it has finished, start NajirKosh again with `run.bat`.

To use NajirKosh later, just double-click `run.bat` again. To stop it, close the black window. After a big
download, the first start can take several minutes while it builds its search index; later starts are fast.

**Newly published judgements:** the downloader remembers which monthly lists it has already read and doesn't
check them again. So running it again carries on or goes further back, but can miss judgements published
since. To get a current copy, close NajirKosh, delete the `data` folder and download again.

**If something goes wrong:** "Setup failed" usually means Python is not installed or Windows can't find it;
reinstall it with "Add python.exe to PATH" ticked. If typing `python` opens the Microsoft Store instead,
Windows isn't finding an installed Python.

## How to use it

- **Search** in the box at the top in Nepali, romanized Nepali or English. Each search adds a topic pill;
  results match all your pills. Type a year or range (`2079`, `since 2075`) or use the year slider.
- **Click a dot** to open the case on the right. **Double-click** it (or press **◎ Focus**) to put it in the
  middle with its judges, laws and citations around it. **Esc** or **← Back** steps back.
- **Read full judgement** shows the whole text with citations and laws highlighted.
- **Group by** (top right) clusters the cases; the **Key** (bottom left) explains the colours.

The full manual is in the app under **Manual · सहायता** at the bottom of the page, and in
[`MANUAL.md`](MANUAL.md).

---

## For developers

A Flask server (`app.py`) over one SQLite database, with a single-page front end in plain JavaScript.
No build step and no test suite: change a file, restart `run.bat`, refresh the browser.

This repository is updated by copying in a complete new version, which replaces its files. To build on
NajirKosh, work in your own fork or copy. To report a problem or suggest a change, open an issue; a change
merged only here would be overwritten by the next update.

### Setting up by hand

`run.bat` does this for you on Windows. By hand, in PowerShell from the project folder:

```powershell
python -m venv .venv
```

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

```powershell
$env:PYTHONIOENCODING="utf-8"
```

```powershell
.\.venv\Scripts\python.exe -m nkp.scraper --sample 200
```

```powershell
.\.venv\Scripts\python.exe app.py
```

`$env:PORT=5001` runs a second copy alongside the main one, and `$env:NKP_NO_BROWSER=1` stops it opening
a browser. The `.bat` launchers are for Windows only; the app has not been tested on macOS or Linux.
`.\.venv\Scripts\python.exe -m nkp.scraper --help` lists the downloader's options.

### Layout

```
run.bat, scrape.bat     launchers (run.bat creates .venv and installs requirements.txt on first run)
app.py                  Flask server: API routes under /api/, serves static/
nkp/db.py               SQLite schema and connect()
nkp/scraper.py          polite, resumable scraper for nkp.gov.np
nkp/extract.py          rule-based extraction from stored HTML into the cases table
nkp/flags.py            search-only aliases and record warnings (run by extract)
nkp/cleanup.py          re-reads act names and headnotes from the stored pages (dry run unless --apply)
nkp/source.py           maps cleaned text back to the page's exact wording
nkp/verbatim.py         swaps cleaned text for the original just before it is shown
nkp/ratio.py            parties and ratio decidendi for the case panel
nkp/partyid.py          which party entries in a judgement are the same party
nkp/tags.py             "about" tags, issue vocabulary, judge/act name merging
nkp/constitution.py     which constitution a bare "संविधान" means
nkp/citecontext.py      where and how a judgement cites an act or section
nkp/textmarks.py        highlights for the full-judgement view
nkp/institutions.py     institutions from party lines
nkp/bench.py            nkp.gov.np's 11 bench (इजलास) types
nkp/roman.py            romanized Nepali, English terms, decision-number parsing
nkp/searchindex.py      in-memory full-text word index
nkp/payload.py          first-screen payload and the case index sent to the browser
static/                 index.html, app.js, style.css, manual.html; vendored force-graph and fonts (offline)
MANUAL.md               the user manual as text (the app shows static/manual.html)
```

### Data and pipeline

All data lives in `data/`, which is git-ignored. Set `NKP_DB` to point at a different database.

- `data/nkp.sqlite3`: the judgements. Tables: `listing` (what the site lists per year and issue),
  `site_tags` (the site's own case type and outcome), `raw` (zlib-compressed page HTML, never modified),
  `cases` (extracted fields, mostly JSON columns) and `progress` (resume markers).
- `data/cache/`: rebuildable caches (case index, word index, ratio, quotes, tags, parties,
  `source.sqlite3`). When the database changes they are rebuilt. With NajirKosh closed, deleting this
  folder is safe.

The pipeline is **scrape → raw → extract → cases**. The scraper stores pages in `raw` and then runs
extraction. To re-extract after changing rules, without downloading anything again:

```powershell
.\.venv\Scripts\python.exe -m nkp.extract
```

`--categories` recomputes only the case-type labels and search text.

### Rules to keep

- **Show the page's own words.** `cases` holds cleaned text (ASCII digits, no joiners, normalised spellings)
  because search and extraction need it. Anything shown to the user goes through `nkp/verbatim.py` to get
  the exact nkp.gov.np wording back. Cleaned values like `subject_norm` and `search_blob` are for search
  only. Never invent text; if a value can't be matched to the page, flag it as not the page's wording.
- **Never edit `raw`.** Everything else can be rebuilt from it.
- **Back up `data/` before changing it,** and don't write to the database while another script is writing.
- **Be polite to nkp.gov.np:** keep the default delay of about one request per second.

Check changes in a real browser on both the paper and the dark theme. The page stamps `app.js` and
`style.css` with their change times, so a normal refresh picks up front-end edits.

**Where to start:** the server routes in `app.py`, then `nkp/extract.py` for how fields are read from a
page, and `static/app.js` for the graph and panel.
