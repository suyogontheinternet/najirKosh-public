"""The list of websites NajirKosh takes official law texts from, or has checked for them: docs/statute-sources.md.
Written again with the missing-laws list (missing.write_all), so the counts stay current. Add a site to SITES
when one is checked, even if nothing on it was usable, so the next search doesn't start over."""
import datetime
import os

from . import store

OUT = os.path.join(os.path.dirname(store.DB_PATH), "..", "docs", "statute-sources.md")

# (site, who runs it, what NajirKosh found there, status when last checked, date checked)
SITES = [
    ("treaties.un.org", "United Nations Treaty Collection", "certified English texts of treaties (UNTS volumes) and the list of who joined each, with dates and reservations", "used", "2026-12-17"),
    ("legal.un.org", "United Nations, Office of Legal Affairs", "a clean copy of the Vienna Convention on the Law of Treaties", "used", "2026-12-17"),
    ("www.un.org", "United Nations", "the Universal Declaration of Human Rights (English booklet)", "used", "2026-12-17"),
    ("un.info.np", "UN Information Centre, Nepal", "a Nepali text of the Universal Declaration of Human Rights, /Net/NeoDocs/View/10516", "the download needs a sign-in", "2026-12-17"),
    ("ohchr.org", "UN Human Rights Office", "the Universal Declaration in Nepali may be there", "refuses programs (403)", "2026-12-17"),
    ("lawcommission.gov.np", "Nepal Law Commission", "the main source: laws in force, by volume and A-Z, and /category/repealed-law/", "used", "2026-12-02"),
    ("moljpa.gov.np", "Ministry of Law, Justice and Parliamentary Affairs", "laws in force (/prevailing-laws); used only for laws lawcommission lacks", "used", "2026-12-02"),
    ("mof.gov.np", "Ministry of Finance", "आर्थिक ऐन for each year 2035-2079 (gazette scans, /content/1095-1146), finance acts and rules; acts list at /category/act, rules at /category/rules", "used", "2026-12-04"),
    ("dop.gov.np", "Department of Printing", "Nepal Gazette (राजपत्र) issues of the 2010s BS as scans (/content/...); the later gazette is on rajpatra.dop.gov.np", "used", "2026-12-04"),
    ("rajpatra.dop.gov.np", "Department of Printing", "the gazette from 2015 BS on", "timed out (site being moved)", "2026-12-02"),
    ("daobanke.moha.gov.np", "District Administration Office, Banke", "मुलुकी ऐन, NPA 2048 and a few acts in its law gallery (/page/law-gallery); everything else there NajirKosh already has", "used", "2026-12-04"),
    ("daokailali.moha.gov.np", "District Administration Office, Kailali", "नेपाल नागरिकता ऐन, २०२० (gazette scan)", "used", "2026-12-04"),
    ("daojajarkot.moha.gov.np", "District Administration Office, Jajarkot", "उपभोक्ता संरक्षण ऐन, २०५४", "used", "2026-12-04"),
    ("daomahotari.moha.gov.np", "District Administration Office, Mahottari", "कारागार ऐन, २०१९", "used", "2026-12-04"),
    ("dccrasuwa.gov.np", "District Coordination Committee, Rasuwa", "करार ऐन, २०५६", "used", "2026-12-02"),
    ("ciaa.gov.np", "Commission for the Investigation of Abuse of Authority", "भ्रष्टाचार निवारण ऐन 2017, सरकारी मुद्दा सम्बन्धी ऐन 2049", "used", "2026-12-02"),
    ("dopm.gov.np", "Department of Prison Management", "प्रहरी नियमावली, २०४९", "used", "2026-12-02"),
    ("nrb.org.np", "Nepal Rastra Bank", "बैङ्क तथा वित्तीय संस्था सम्बन्धी ऐन, २०६३", "used", "2026-12-02"),
    ("wecs.gov.np", "Water and Energy Commission Secretariat", "औद्योगिक व्यवसाय ऐन, २०४९", "used", "2026-12-04"),
    ("dor.gov.np", "Department of Roads", "वातावरण संरक्षण ऐन, २०५३", "used", "2026-12-04"),
    ("moid.gov.np", "Ministry of Physical Infrastructure and Transport", "the 2063 act on private investment in infrastructure", "used", "2026-12-04"),
    ("ncrc.gov.np", "National Child Rights Council", "बाल न्याय (कार्यविधि) नियमावली, २०६३", "used", "2026-12-04"),
    ("giwmscdnone.gov.np", "the government's shared file host (most sites above keep their PDFs here)", "अपाङ्ग संरक्षण तथा कल्याण ऐन, २०३९", "used", "2026-12-04"),
    ("supremecourt.gov.np", "Supreme Court of Nepal", "court rules and codes at /web/courtrules and /web/legalmaterials (and the same list on each court's page, /court/<name>/legalmaterials): पुनरावेदन अदालत नियमावली, २०४८, the first उच्च अदालत नियमावली, २०७३, लेखापढी व्यवसायी नियमावली, २०५१; the rest NajirKosh already has, or are directives (निर्देशिका)", "used", "2026-12-16"),
    ("ag.gov.np", "Office of the Attorney General", "nothing useful", "checked", "2026-12-02"),
    ("repository.lawcommission.gov.np", "Nepal Law Commission", "an older archive of Law Commission files", "unreachable", "2026-12-02"),
    ("nepallawsociety.org", "Nepal Law Society (not a government site)", "संविधानसभा नियमावली, २०६५", "used, labelled as not official", "2026-12-04"),
    ("legal-tools.org", "ICC Legal Tools Database (not a government site)", "the Law Commission's English translation of सशस्त्र प्रहरी नियमावली, २०६०", "used, labelled as a translation", "2026-12-04"),
    ("natlex.ilo.org", "International Labour Organization (not a government site)", "laws in translation", "refuses downloads (403)", "2026-12-04"),
]


def write(con):
    used = {r[0]: r[1] for r in con.execute("SELECT source, COUNT(*) FROM docs WHERE file IS NOT NULL GROUP BY source")}
    md = ["# Sources of official law texts", "",
          "Updated %s. Every site NajirKosh takes law files from, or has checked for them, with how many files it holds "
          "from each. A law is taken from another site only when lawcommission.gov.np doesn't have it, and the panel names "
          "the site it came from. Files Suyog supplied are counted under \"supplied\"." % datetime.date.today().isoformat(), "",
          "| Site | Who runs it | Files in NajirKosh | What's there | Status | Checked |", "|---|---|---|---|---|---|"]
    for site, who, what, status, when in SITES:
        md.append("| %s | %s | %d | %s | %s | %s |" % (site, who, used.get(site, 0), what, status, when))
    if used.get("supplied"):
        md.append("| supplied | files Suyog sent (Law Commission copies) | %d | | used | |" % used["supplied"])
    with open(os.path.normpath(OUT), "w", encoding="utf-8") as fh:
        fh.write("\n".join(md) + "\n")
