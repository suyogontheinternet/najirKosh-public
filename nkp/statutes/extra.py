"""Laws that lawcommission.gov.np doesn't list, found by Suyog on other government sites (2026-12-02).

Each file was checked by hand: the right law and year, and an official file rather than a commentary or a
retyped copy. Most are the Law Commission's own file (its pages carry "www.lawcommission.gov.np") published on
another office's site. Each is shown with its own source and is used only for a law lawcommission.gov.np lacks.

    python -m nkp.statutes.scrape --extra     add or refresh them (also runs after each monthly check)
"""
import hashlib
import json
import os

import fitz

from . import store

EXTRA = [
    dict(title="मुलुकी ऐन, २०२०", kind="act", structure="mahal", source="daobanke.moha.gov.np",
         label="daobanke.moha.gov.np (District Administration Office, Banke; Ministry of Home Affairs)",
         page="https://daobanke.moha.gov.np/post/old-muluki-yen-2020",
         pdf="https://daobanke.moha.gov.np/upload/423b75b4fd65c86138bbeb700c27f502/files/%E0%A4%AE%E0%A5%81%E0%A4%B2%E0%A5%81%E0%A4%95%E0%A5%80_%E0%A4%8F%E0%A5%87%E0%A4%A8.pdf"),
    dict(title="न्याय प्रशासन ऐन, २०४८", kind="act", source="daobanke.moha.gov.np",
         label="daobanke.moha.gov.np (District Administration Office, Banke; Ministry of Home Affairs)",
         page="https://daobanke.moha.gov.np/post/nyaya-prasans-yen",
         pdf="https://daobanke.moha.gov.np/upload/423b75b4fd65c86138bbeb700c27f502/files/%E0%A4%A8%E0%A5%8D%E0%A4%AF%E0%A4%BE%E0%A4%AF_%E0%A4%AA%E0%A5%8D%E0%A4%B0%E0%A4%B6%E0%A4%BE%E0%A4%B8%E0%A4%A8_%E0%A4%90%E0%A4%A8_%E0%A5%A8%E0%A5%A6%E0%A5%AA%E0%A5%AE.pdf"),
    dict(title="भ्रष्टाचार निवारण ऐन, २०१७", kind="act", source="ciaa.gov.np",
         label="ciaa.gov.np (Commission for the Investigation of Abuse of Authority)",
         page="https://ciaa.gov.np/resources/acts-rules/publication-38",
         pdf="https://ciaa.gov.np/storage/publicationsAndReports/14604535642017.pdf"),
    dict(title="सरकारी मुद्दा सम्बन्धी ऐन, २०४९", kind="act", source="ciaa.gov.np",
         label="ciaa.gov.np (Commission for the Investigation of Abuse of Authority)",
         page="https://ciaa.gov.np/resources/acts-rules/publication-96",
         pdf="https://ciaa.gov.np/storage/publicationsAndReports/ZhpWe0.pdf"),
    dict(title="करार ऐन, २०५६", kind="act", source="dccrasuwa.gov.np",
         label="dccrasuwa.gov.np (District Coordination Committee, Rasuwa)",
         page="https://dccrasuwa.gov.np/detail/17",
         pdf="https://dccrasuwa.gov.np/download-notice-file/Notices-202504171042563062.pdf"),
    dict(title="प्रहरी नियमावली, २०४९", kind="regulation", source="dopm.gov.np",
         label="dopm.gov.np (Department of Prison Management)",
         page="https://dopm.gov.np/content/31/police-romans-2049/",
         pdf="https://giwmscdnone.gov.np/media/pdf_upload/prahari-1640069677_5scau7f.pdf"),
    dict(title="बैङ्क तथा वित्तीय संस्था सम्बन्धी ऐन, २०६३", kind="act", source="nrb.org.np", sheet=2,
         label="nrb.org.np (Nepal Rastra Bank)",
         page="https://www.nrb.org.np/contents/uploads/2020/01/Bank-Tatha-Vittiya-Sanstha-Sambandhi-1...-2063.pdf",
         pdf="https://www.nrb.org.np/contents/uploads/2020/01/Bank-Tatha-Vittiya-Sanstha-Sambandhi-1...-2063.pdf"),
    dict(title="नागरिक अधिकार ऐन, २०१२", kind="act", structure="scanned", source="dop.gov.np",
         label="dop.gov.np (Department of Printing: Nepal Gazette, खण्ड ५ संख्या १४, २०१२/०८/१३)",
         page="https://dop.gov.np/content/14198/2012-5-sankhya-14-2012-8-13-part-1/",
         pdf="https://giwmscdnone.gov.np/media/pdf_upload/%E0%A5%A6%E0%A5%AB-%E0%A5%A7%E0%A5%AA-%E0%A5%A6%E0%A5%A7-%E0%A4%95%E0%A4%BE%E0%A4%A8%E0%A5%82%E0%A4%A8%20%E0%A4%B5%E0%A4%BF%E0%A4%AD%E0%A4%BE%E0%A4%97-%E0%A4%9C%E0%A4%A8%E0%A4%A4%E0%A4%BE%E0%A4%B2%E0%A4%BE%E0%A4%B0%E0%A5%8D%E0%A4%87%20%E0%A4%A8%E0%A4%BE%E0%A4%97%E0%A4%B0%E0%A4%BF%E0%A4%95%20%E0%A4%85%E0%A4%A7%E0%A4%BF%E0%A4%95%E0%A4%BE%E0%A4%B0%20%E0%A4%A6%E0%A4%BF%E0%A4%8F%E0%A4%95%E0%A5%8B%20%E0%A4%90%E0%A4%A8%20%E0%A5%A8%E0%A5%A6%E0%A5%A7%E0%A5%A8-%E0%A5%AF%E0%A5%AD-%E0%A5%A7%E0%A5%A6%E0%A5%AC_ba5kqb7.pdf"),
    # 2026-12-04, from Suyog. The Ministry of Finance's copy is the Nepal Gazette as printed (a scan with no text
    # layer): where each दफा starts was marked by hand on the pages (page, points from the top), dafa 1-20; the
    # अनुसूची (schedules) from page 9 on are not mapped.
    dict(title="आर्थिक ऐन, २०५८", kind="act", structure="manual", source="mof.gov.np",
         label="mof.gov.np (Ministry of Finance): Nepal Gazette, खण्ड ५१ अतिरिक्ताङ्क ६०, २०५८-०९-१८",
         page="https://mof.gov.np/content/1116/economic-ain--2057/",
         pdf="https://giwmscdnone.gov.np/media/pdf_upload/%E0%A4%86%E0%A4%B0%E0%A5%8D%E0%A4%A5%E0%A4%BF%E0%A4%95%20%E0%A4%90%E0%A4%A8%20%E0%A5%A8%E0%A5%A6%E0%A5%AB%E0%A5%AE_20201123042737_znwxs4o.pdf",
         note="The copy is a scan of the Nepal Gazette (राजपत्र) as first printed, with no text to read: NajirKosh marked where "
              "each दफा starts by hand. Later amendments are not in it.",
         top=106, bottom=752,
         sections=[("1", 1, 312), ("2", 1, 492), ("3", 1, 690), ("4", 2, 130), ("5", 2, 278), ("6", 2, 373), ("7", 2, 459),
                   ("8", 3, 420), ("9", 4, 189), ("10", 4, 585), ("11", 4, 650), ("12", 5, 124), ("13", 5, 233), ("14", 5, 319),
                   ("15", 5, 585), ("16", 6, 213), ("17", 6, 634), ("18", 7, 281), ("19", 7, 697), ("20", 8, 308)],
         end=(8, 425)),
    # 2026-12-04, from Suyog: the gazette of 2020 as first printed (a scan with no text layer), दफा 1-17 marked by hand.
    dict(title="नेपाल नागरिकता ऐन, २०२०", kind="act", structure="manual", source="daokailali.moha.gov.np",
         label="daokailali.moha.gov.np (District Administration Office, Kailali; Ministry of Home Affairs): Nepal Gazette, भाग २",
         page="https://daokailali.moha.gov.np/en/post/na-pa-l-na-gara-kata-aina-2075",
         pdf="https://daokailali.moha.gov.np/upload/5a8e2b5801ee52888193472a1c6330f3/files/%E0%A4%A8%E0%A5%87%E0%A4%AA%E0%A4%BE%E0%A4%B2_%E0%A4%A8%E0%A4%BE%E0%A4%97%E0%A4%B0%E0%A4%BF%E0%A4%95%E0%A4%A4%E0%A4%BE_%E0%A4%90%E0%A4%A8_%E0%A5%A8%E0%A5%A6%E0%A5%A8%E0%A5%A6.pdf",
         note="The copy is a scan of the Nepal Gazette as first printed in 2020, with no text to read: NajirKosh marked where "
              "each दफा starts by hand. Later amendments are not in it.",
         top=72, bottom=732,
         sections=[("1", 0, 489), ("2", 0, 562), ("3", 1, 133), ("4", 1, 569), ("5", 1, 677), ("6", 2, 83), ("7", 2, 655),
                   ("8", 3, 79), ("9", 3, 164), ("10", 3, 403), ("11", 4, 248), ("12", 4, 329), ("13", 4, 482), ("14", 4, 560),
                   ("15", 4, 652), ("16", 5, 160), ("17", 5, 223)],
         end=(5, 515)),
    dict(title="आयकर ऐन, २०३१", kind="act", source="supplied", local="aayakar-ain-2031_lawcommission.pdf",
         label="Nepal Law Commission file (supplied copy)", page=None,
         note="It is the Law Commission's own file (its pages carry www.lawcommission.gov.np), which lawcommission.gov.np no "
              "longer lists; NajirKosh keeps a copy supplied by hand."),
    # 2026-12-04, third batch from Suyog. Text files are read automatically; gazette scans either marked by hand
    # (short ones) or kept as 'scanned' (a link only).
    dict(title="उपभोक्ता संरक्षण ऐन, २०५४", kind="act", source="daojajarkot.moha.gov.np",
         label="daojajarkot.moha.gov.np (District Administration Office, Jajarkot; Ministry of Home Affairs)", page=None,
         pdf="https://daojajarkot.moha.gov.np/assets/111/%E0%A4%89%E0%A4%AA%E0%A4%AD%E0%A5%8B%E0%A4%95%E0%A5%8D%E0%A4%A4%E0%A4%BE_%E0%A4%B8%E0%A4%82%E0%A4%B0%E0%A4%95%E0%A5%8D%E0%A4%B7%E0%A4%A3_%E0%A4%90%E0%A4%A8_%E0%A5%A8%E0%A5%A6%E0%A5%AB%E0%A5%AA.pdf/file"),
    dict(title="वातावरण संरक्षण ऐन, २०५३", kind="act", source="dor.gov.np", label="dor.gov.np (Department of Roads)",
         page="https://dor.gov.np/home/law/force/environment-protection-act-2053",
         pdf="https://dor.gov.np/home/law/force/environment-protection-act-2053"),
    dict(title="औद्योगिक व्यवसाय ऐन, २०४९", kind="act", source="wecs.gov.np", label="wecs.gov.np (Water and Energy Commission Secretariat)",
         page="https://wecs.gov.np/content/74/industrial-business-ain--2089/",
         pdf="https://giwmscdnone.gov.np/media/pdf_upload/Industrial%20Enterprises%20Act%2C%202049_rvvmpym.pdf"),
    dict(title="कारागार ऐन, २०१९", kind="act", source="daomahotari.moha.gov.np",
         label="daomahotari.moha.gov.np (District Administration Office, Mahottari; Ministry of Home Affairs)", page=None,
         pdf="https://daomahotari.moha.gov.np/assets/54/%E0%A4%95%E0%A4%BE%E0%A4%B0%E0%A4%BE%E0%A4%97%E0%A4%BE%E0%A4%B0_%E0%A4%90%E0%A4%A8_%E0%A5%A8%E0%A5%A6%E0%A5%A7%E0%A5%AF.pdf/file"),
    dict(title="सशस्त्र प्रहरी नियमावली, २०६०", kind="regulation", structure="translation", source="legal-tools.org",
         label="legal-tools.org (ICC Legal Tools Database): the Law Commission's English translation", page="https://www.legal-tools.org/doc/8fbb49/",
         pdf="https://www.legal-tools.org/doc/8fbb49/pdf",
         note="The only copy found is the Law Commission's English translation (Armed Police Force Rules, 2060); the Nepali text is the authoritative one."),
    dict(title="केही सार्वजनिक (अपराध र सजाय) ऐन, २०२७", kind="act", source="daobanke.moha.gov.np",
         label="daobanke.moha.gov.np (District Administration Office, Banke; Ministry of Home Affairs)", page=None,
         pdf="https://daobanke.moha.gov.np/assets/23/%E0%A4%95%E0%A5%87%E0%A4%B9%E0%A5%80_%E0%A4%B8%E0%A4%BE%E0%A4%B0%E0%A5%8D%E0%A4%B5%E0%A4%9C%E0%A4%A8%E0%A4%BF%E0%A4%95_%E0%A4%85%E0%A4%AA%E0%A4%B0%E0%A4%BE%E0%A4%A7_%E0%A4%B0_%E0%A4%B8%E0%A4%9C.pdf/file"),
    dict(title="विवाह दर्ता ऐन, २०२८", kind="act", source="daobanke.moha.gov.np",
         label="daobanke.moha.gov.np (District Administration Office, Banke; Ministry of Home Affairs)", page=None,
         pdf="https://daobanke.moha.gov.np/assets/23/%E0%A4%B5%E0%A4%BF%E0%A4%B5%E0%A4%BE%E0%A4%B9_%E0%A4%A6%E0%A4%B0%E0%A5%8D%E0%A4%A4%E0%A4%BE_%E0%A4%8F%E0%A5%87%E0%A4%A8_%E0%A5%A8%E0%A5%A6%E0%A5%A8%E0%A5%A6.pdf/file"),
    dict(title="पूर्वाधार संरचनाको निर्माण तथा सञ्चालनमा निजी लगानी सम्बन्धी ऐन, २०६३", kind="act", source="moid.gov.np",
         label="moid.gov.np (Ministry of Physical Infrastructure and Transport)",
         page="https://moid.gov.np/content/22/act-2063-regarding-private-investment-in-the/",
         pdf="https://giwmscdnone.gov.np/media/pdf_upload/purbadhar-sanrchanako-nirman_1558855761_ojhs5eo.pdf"),
    dict(title="संविधानसभा नियमावली, २०६५", kind="regulation", source="nepallawsociety.org",
         label="nepallawsociety.org (Nepal Law Society; not a government site)", page=None,
         pdf="https://nepallawsociety.org/uploads/attachments/u7snguiwaugcqx5p.pdf"),
    dict(title="अपाङ्ग संरक्षण तथा कल्याण ऐन, २०३९", kind="act", source="giwmscdnone.gov.np",
         label="giwmscdnone.gov.np (the government's shared file host)", page=None,
         pdf="https://giwmscdnone.gov.np/media/app/public/275/posts/1712055621_3.pdf"),
    dict(title="बाल न्याय (कार्यविधि) नियमावली, २०६३", kind="regulation", source="ncrc.gov.np",
         label="ncrc.gov.np (National Child Rights Council)",
         page="https://ncrc.gov.np/content/6/child-justice-proverbial-provide-rules--2063/",
         pdf="https://giwmscdnone.gov.np/media/pdf_upload/%E0%A4%AC%E0%A4%BE%E0%A4%B2%20%E0%A4%A8%E0%A5%8D%E0%A4%AF%E0%A4%BE%E0%A4%AF%20%E0%A4%95%E0%A4%BE%E0%A4%B0%E0%A5%8D%E0%A4%AF%E0%A4%B5%E0%A4%BF%E0%A4%A7%E0%A4%BF%20%E0%A4%A8%E0%A4%BF%E0%A4%AF%E0%A4%AE%E0%A4%BE%E0%A4%B5%E0%A4%B2%E0%A5%80%2C%20%E0%A5%A8%E0%A5%A6%E0%A5%AC%E0%A5%A9_rcfztlh.pdf"),
    dict(title="नेपाल विशेष अदालत ऐन, २०१३", kind="act", structure="manual", source="dop.gov.np",
         label="dop.gov.np (Department of Printing): Nepal Gazette, खण्ड ६ अतिरिक्ताङ्क ७, २०१३-०३-२७",
         page="https://dop.gov.np/content/14261/2013-6-ari-7-2013-3-27/",
         pdf="https://giwmscdnone.gov.np/media/pdf_upload/07-01%20%E0%A4%A8%E0%A5%87%E0%A4%AA%E0%A4%BE%E0%A4%B2%20%E0%A4%B5%E0%A4%BF%E0%A4%B6%E0%A5%87%E0%A4%B7%20%E0%A4%85%E0%A4%A6%E0%A4%BE%E0%A4%B2%E0%A4%A4%20%E0%A4%90%E0%A4%A8%2C%20%E0%A5%A8%E0%A5%A6%E0%A5%A7%E0%A5%A9_jz0jibx.pdf",
         note="The copy is a scan of the Nepal Gazette as first printed, with no text to read: NajirKosh marked where each दफा starts by hand.",
         top=95, bottom=740,
         sections=[("1", 1, 236), ("2", 1, 322), ("3", 1, 615), ("4", 2, 109), ("5", 2, 234), ("6", 2, 303), ("7", 2, 405),
                   ("8", 2, 503), ("9", 2, 580), ("10", 2, 634), ("11", 3, 134)], end=(3, 225)),
    dict(title="नेपाल राष्ट्र बैंक ऐन, २०१२", kind="act", structure="manual", source="dop.gov.np",
         label="dop.gov.np (Department of Printing): Nepal Gazette, खण्ड ५ संख्या १५, २०१२-०८-२०",
         page="https://dop.gov.np/content/14201/2012-5-sankhya-15-2012-8-20/",
         pdf="https://giwmscdnone.gov.np/media/pdf_upload/%E0%A5%A6%E0%A5%AB-%E0%A5%A7%E0%A5%AB-%E0%A4%95%E0%A4%BE%E0%A4%A8%E0%A5%82%E0%A4%A8%20%E0%A4%B5%E0%A4%BF%E0%A4%AD%E0%A4%BE%E0%A4%97-%E0%A4%A8%E0%A5%87%E0%A4%AA%E0%A4%BE%E0%A4%B2%20%E0%A4%B0%E0%A4%BE%E0%A4%B7%E0%A5%8D%E0%A4%9F%E0%A5%8D%E0%A4%B0%20%E0%A4%AC%E0%A5%88%E0%A4%82%E0%A4%95%20%E0%A4%97%E0%A4%A0%E0%A4%A8%20%E0%A4%97%E0%A4%B0%E0%A5%8D%E0%A4%A8%E0%A4%95%E0%A5%8B%20%E0%A4%A8%E0%A4%BF%E0%A4%AE%E0%A4%BF%E0%A4%A4%E0%A5%8D%E0%A4%A4%20%E0%A4%AC%E0%A4%A8%E0%A5%87%E0%A4%95%E0%A5%8B%20%E0%A4%90%E0%A4%A8-%E0%A5%A7%E0%A5%A8%E0%A5%A7-%E0%A5%A7%E0%A5%A9%E0%A5%AC_tutrsuh.pdf",
         note="The copy is a scan of the Nepal Gazette as first printed, with no text to read: NajirKosh marked where each दफा starts by hand. Later amendments are not in it.",
         top=75, bottom=722,
         sections=[("1", 1, 426), ("2", 1, 584), ("3", 2, 533), ("4", 3, 114), ("5", 3, 191), ("6", 3, 474), ("7", 4, 284),
                   ("8", 4, 599), ("9", 5, 134), ("10", 5, 418), ("11", 6, 114), ("12", 6, 335), ("13", 6, 404), ("14", 6, 565),
                   ("15", 7, 202), ("16", 7, 252), ("17", 7, 346), ("18", 8, 384), ("19", 10, 93), ("20", 10, 307), ("21", 10, 403),
                   ("22", 10, 608), ("23", 11, 98), ("24", 11, 549), ("25", 11, 629), ("26", 13, 153), ("27", 13, 513),
                   ("28", 14, 444), ("29", 14, 564), ("30", 15, 132), ("31", 15, 180)], end=(15, 258)),
    dict(title="सर्वोच्च अदालत नियमावली, २०१३", kind="regulation", structure="scanned", source="dop.gov.np",
         label="dop.gov.np (Department of Printing): Nepal Gazette, खण्ड ६ संख्या २२, २०१३-०६-०९ (परिच्छेद १-५)",
         page="https://dop.gov.np/content/14343/2013-6-sankhya-22-2013-6-9-part-1/",
         pdf="https://giwmscdnone.gov.np/media/pdf_upload/22-01%20%E0%A4%B8%E0%A4%B0%E0%A5%8D%E0%A4%B5%E0%A5%80%E0%A4%9A%20%E0%A4%85%E0%A4%A6%E0%A4%BE%E0%A4%B2%E0%A4%A4%20%E0%A4%A8%E0%A4%BF%E0%A4%AF%E0%A4%AE%E0%A4%BE%E0%A4%B5%E0%A4%B2%E0%A5%80%20%E0%A5%A8%E0%A5%A6%E0%A5%A7%E0%A5%A9_l4e86bm.pdf",
         note="The rest of the नियमावली (परिच्छेद ६ on) is in the gazette of २०१३-०९-२४: https://dop.gov.np/content/14392/2013-6-sankhya-35-2013-9-24-part-2/"),
    dict(title="आर्थिक ऐन, २०५३", kind="act", structure="scanned", source="mof.gov.np",
         label="mof.gov.np (Ministry of Finance): Nepal Gazette", page="https://mof.gov.np/content/1121/economic-ain--2053/",
         pdf="https://giwmscdnone.gov.np/media/pdf_upload/%E0%A4%86%E0%A4%B0%E0%A5%8D%E0%A4%A5%E0%A4%BF%E0%A4%95%20%E0%A4%90%E0%A4%A8%20%E0%A5%A8%E0%A5%A6%E0%A5%AB%E0%A5%A9_20201123033818_xb9nncq.pdf"),
    dict(title="आर्थिक ऐन, २०३९", kind="act", structure="scanned", source="mof.gov.np",
         label="mof.gov.np (Ministry of Finance): Nepal Gazette", page="https://mof.gov.np/content/1134/economic-ain--2039/",
         pdf="https://giwmscdnone.gov.np/media/pdf_upload/1628159609_%E0%A4%86%E0%A4%B0%E0%A5%8D%E0%A4%A5%E0%A4%BF%E0%A4%95%20%E0%A4%90%E0%A4%A8%20%E0%A5%A8%E0%A5%A6%E0%A5%A9%E0%A5%AF_pg43rar.pdf"),
    # 2026-12-04: the आर्थिक ऐन of other years that judgements cite, from mof.gov.np's own series (content pages 1095-1146).
    # All but 2065 are gazette scans with no text, so only a link.
    dict(title="आर्थिक ऐन, २०३७", kind="act", structure="scanned", source="mof.gov.np", label="mof.gov.np (Ministry of Finance): Nepal Gazette",
         page="https://mof.gov.np/content/1136/economic-ain--2037/", pdf="https://giwmscdnone.gov.np/media/pdf_upload/1628160940_%E0%A4%86%E0%A4%B0%E0%A5%8D%E0%A4%A5%E0%A4%BF%E0%A4%95%20%E0%A4%90%E0%A4%A8%20%E0%A5%A8%E0%A5%A6%E0%A5%A9%E0%A5%AD_brozqtl.pdf"),
    dict(title="आर्थिक ऐन, २०३८", kind="act", structure="scanned", source="mof.gov.np", label="mof.gov.np (Ministry of Finance): Nepal Gazette",
         page="https://mof.gov.np/content/1135/economic-ain--2038/", pdf="https://giwmscdnone.gov.np/media/pdf_upload/1628159962_%E0%A4%86%E0%A4%B0%E0%A5%8D%E0%A4%A5%E0%A4%BF%E0%A4%95%20%E0%A4%90%E0%A4%A8%20%E0%A5%A8%E0%A5%A6%E0%A5%A9%E0%A5%AE_wpwjgco.pdf"),
    dict(title="आर्थिक ऐन, २०४०", kind="act", structure="scanned", source="mof.gov.np", label="mof.gov.np (Ministry of Finance): Nepal Gazette",
         page="https://mof.gov.np/content/1131/economic-ain--2040/", pdf="https://giwmscdnone.gov.np/media/pdf_upload/%E0%A4%86%E0%A4%B0%E0%A5%8D%E0%A4%A5%E0%A4%BF%E0%A4%95%20%E0%A4%90%E0%A4%A8%20%E0%A5%A8%E0%A5%A6%E0%A5%AA%E0%A5%A6_20201123031553_mjuufuc.pdf"),
    dict(title="आर्थिक ऐन, २०४१", kind="act", structure="scanned", source="mof.gov.np", label="mof.gov.np (Ministry of Finance): Nepal Gazette",
         page="https://mof.gov.np/content/1130/economic-ain--2041/", pdf="https://giwmscdnone.gov.np/media/pdf_upload/%E0%A4%86%E0%A4%B0%E0%A5%8D%E0%A4%A5%E0%A4%BF%E0%A4%95%20%E0%A4%90%E0%A4%A8%20%E0%A5%A8%E0%A5%A6%E0%A5%AA%E0%A5%A7_20201123031737_hxhwlwm.pdf"),
    dict(title="आर्थिक ऐन, २०४२", kind="act", structure="scanned", source="mof.gov.np", label="mof.gov.np (Ministry of Finance): Nepal Gazette",
         page="https://mof.gov.np/content/1129/economic-ain--2042/", pdf="https://giwmscdnone.gov.np/media/pdf_upload/%E0%A4%86%E0%A4%B0%E0%A5%8D%E0%A4%A5%E0%A4%BF%E0%A4%95%20%E0%A4%90%E0%A4%A8%20%E0%A5%A8%E0%A5%A6%E0%A5%AA%E0%A5%A8_20201123031855_yeextfa.pdf"),
    dict(title="आर्थिक ऐन, २०४३", kind="act", structure="scanned", source="mof.gov.np", label="mof.gov.np (Ministry of Finance): Nepal Gazette",
         page="https://mof.gov.np/content/1128/economic-ain--2043/", pdf="https://giwmscdnone.gov.np/media/pdf_upload/%E0%A4%86%E0%A4%B0%E0%A5%8D%E0%A4%A5%E0%A4%BF%E0%A4%95%20%E0%A4%90%E0%A4%A8%20%E0%A5%A8%E0%A5%A6%E0%A5%AA%E0%A5%A9_20201123032147_zqkoses.pdf"),
    dict(title="आर्थिक ऐन, २०४५", kind="act", structure="scanned", source="mof.gov.np", label="mof.gov.np (Ministry of Finance): Nepal Gazette",
         page="https://mof.gov.np/content/1127/economic-ain--2045/", pdf="https://giwmscdnone.gov.np/media/pdf_upload/%E0%A4%86%E0%A4%B0%E0%A5%8D%E0%A4%A5%E0%A4%BF%E0%A4%95%20%E0%A4%90%E0%A4%A8%20%E0%A5%A8%E0%A5%A6%E0%A5%AA%E0%A5%AB_20201123032546_d8gvxl9.pdf"),
    dict(title="आर्थिक ऐन, २०४६", kind="act", structure="scanned", source="mof.gov.np", label="mof.gov.np (Ministry of Finance): Nepal Gazette",
         page="https://mof.gov.np/content/1126/economic-ain--2046/", pdf="https://giwmscdnone.gov.np/media/pdf_upload/%E0%A4%86%E0%A4%B0%E0%A5%8D%E0%A4%A5%E0%A4%BF%E0%A4%95%20%E0%A4%90%E0%A4%A8%20%E0%A5%A8%E0%A5%A6%E0%A5%AA%E0%A5%AC_20201123032650_4furmoy.pdf"),
    dict(title="आर्थिक ऐन, २०५१", kind="act", structure="scanned", source="mof.gov.np", label="mof.gov.np (Ministry of Finance): Nepal Gazette",
         page="https://mof.gov.np/content/1123/economic-ain--2051/", pdf="https://giwmscdnone.gov.np/media/pdf_upload/%E0%A4%86%E0%A4%B0%E0%A5%8D%E0%A4%A5%E0%A4%BF%E0%A4%95%20%E0%A4%90%E0%A4%A8%20%E0%A5%A8%E0%A5%A6%E0%A5%AB%E0%A5%A7_20201123033230_9gotjhu.pdf"),
    dict(title="आर्थिक ऐन, २०५४", kind="act", structure="scanned", source="mof.gov.np", label="mof.gov.np (Ministry of Finance): Nepal Gazette",
         page="https://mof.gov.np/content/1120/economic-ain--2054/", pdf="https://giwmscdnone.gov.np/media/pdf_upload/%E0%A4%86%E0%A4%B0%E0%A5%8D%E0%A4%A5%E0%A4%BF%E0%A4%95%20%E0%A4%90%E0%A4%A8%20%E0%A5%A8%E0%A5%A6%E0%A5%AB%E0%A5%AA_20201123034006_vf2asdv.pdf"),
    dict(title="आर्थिक ऐन, २०५५", kind="act", structure="scanned", source="mof.gov.np", label="mof.gov.np (Ministry of Finance): Nepal Gazette",
         page="https://mof.gov.np/content/1119/economic-ain--2055/", pdf="https://giwmscdnone.gov.np/media/pdf_upload/%E0%A4%86%E0%A4%B0%E0%A5%8D%E0%A4%A5%E0%A4%BF%E0%A4%95%20%E0%A4%90%E0%A4%A8%20%E0%A5%A8%E0%A5%A6%E0%A5%AB%E0%A5%AB_20201123034312_1v62hzp.pdf"),
    dict(title="आर्थिक ऐन, २०६५", kind="act", structure="bill", source="mof.gov.np", label="mof.gov.np (Ministry of Finance)",
         page="https://mof.gov.np/content/1109/economic-ain--2065/", pdf="https://giwmscdnone.gov.np/media/pdf_upload/ArthikAin_2065_20140720063239_bgblkrd.pdf",
         note="mof.gov.np lists this file as आर्थिक ऐन, २०६५, but its text is the bill (विधेयक) as put to the legislature; the act as passed may differ."),
    # Law Commission files (their pages carry www.lawcommission.gov.np) that lawcommission.gov.np no longer lists;
    # Suyog supplied the files (2026-12-04). Both laws were repealed: करार by the करार ऐन, २०५६, कोर्ट फी by the
    # केही नेपाल कानूनलाई संशोधन, एकीकरण, समायोजन र खारेज गर्ने ऐन, २०७४.
    dict(title="करार सम्बन्धी ऐन, २०२३", kind="act", source="supplied", local="karar-sambandhi-ain-2023_lawcommission.pdf",
         label="Nepal Law Commission file (supplied copy)", page=None,
         note="It is the Law Commission's own file (its pages carry www.lawcommission.gov.np), which lawcommission.gov.np no "
              "longer lists; NajirKosh keeps a copy supplied by hand. The law was later repealed (by the करार ऐन, २०५६)."),
    dict(title="कोर्ट फी ऐन, २०१७", kind="act", source="supplied", local="court-fee-ain-2017_lawcommission.pdf",
         label="Nepal Law Commission file (supplied copy)", page=None,
         note="It is the Law Commission's own file (its pages carry www.lawcommission.gov.np), which lawcommission.gov.np no "
              "longer lists; NajirKosh keeps a copy supplied by hand. Its first page says the act was repealed in 2074."),
    # 2026-12-12, from Suyog: the Bar Council's own rule, cited in नि.नं. 10715; lawcommission.gov.np doesn't list it.
    # The file is a scan of the signed copy (no text layer): नियम 1-35 marked by hand (pages 1-13; the अनुसूची
    # on pages 14-16 are not mapped).
    dict(title="नेपाल कानून व्यवसायी परिषद् (कानून शिक्षा) नियमावली, २०७७", kind="regulation", structure="manual",
         source="nepalbarcouncil.org.np",
         note="The copy is a scan of the Bar Council's signed copy, with no text to read: NajirKosh marked where each नियम "
              "starts by hand. The अनुसूची (syllabus schedules) are not mapped.",
         top=60, bottom=752,
         sections=[("1", 0, 337), ("2", 0, 412), ("3", 0, 708), ("4", 1, 652), ("5", 2, 384), ("6", 3, 99), ("7", 4, 105),
                   ("8", 4, 375), ("9", 4, 522), ("10", 4, 665), ("11", 5, 235), ("12", 5, 627), ("13", 6, 199), ("14", 6, 235),
                   ("15", 6, 270), ("16", 6, 504), ("17", 6, 553), ("18", 7, 272), ("19", 7, 517), ("20", 8, 99), ("21", 8, 214),
                   ("22", 9, 108), ("23", 9, 414), ("24", 10, 349), ("25", 10, 469), ("26", 10, 568), ("27", 10, 640),
                   ("28", 11, 107), ("29", 11, 438), ("30", 11, 458), ("31", 11, 653), ("32", 12, 313), ("33", 12, 388),
                   ("34", 12, 463), ("35", 12, 537)],
         end=(12, 600),
         label="nepalbarcouncil.org.np (Nepal Bar Council)",
         page="https://nepalbarcouncil.org.np/content/95/nepal-law-practitioners-council--law-education--regulations-/",
         pdf="https://giwmscdnone.gov.np/media/pdf_upload/%E0%A4%A8%E0%A5%87%E0%A4%AA%E0%A4%BE%E0%A4%B2%20%E0%A4%95%E0%A4%BE%E0%A4%A8%E0%A5%82%E0%A4%A8%20%E0%A4%B5%E0%A5%8D%E0%A4%AF%E0%A4%B5%E0%A4%B8%E0%A4%BE%E0%A4%AF%E0%A5%80%20%E0%A4%AA%E0%A4%B0%E0%A4%BF%E0%A4%B7%E0%A4%A6%E0%A5%8D%20(%E0%A4%95%E0%A4%BE%E0%A4%A8%E0%A5%82%E0%A4%A8%20%E0%A4%B6%E0%A4%BF%E0%A4%95%E0%A5%8D%E0%A4%B7%E0%A4%BE)%20%E0%A4%A8%E0%A4%BF%E0%A4%AF%E0%A4%AE%E0%A4%BE%E0%A4%B5%E0%A4%B2%E0%A5%80%2C%20%E0%A5%A8%E0%A5%A6%E0%A5%AD%E0%A5%AD_oncu98j.pdf"),
    # 2026-12-12, from Suyog: Tribhuvan University's own printed copy (amended up to 2080/03/12), cited as
    # "त्रिभुवन विश्वविद्यालय सङ्गठन तथा शैक्षिक प्रशासनसम्बन्धी नियम, 2050" (नि.नं. 10715 and 14 more).
    dict(title="त्रिभुवन विश्वविद्यालय संगठन तथा शैक्षिक प्रशासनसम्बन्धी नियमावली, २०५०", kind="regulation",
         source="portal.tu.edu.np", label="portal.tu.edu.np (Tribhuvan University)",
         page="https://portal.tu.edu.np/downloads/2025_01_20_12_43_45.pdf",
         pdf="https://portal.tu.edu.np/downloads/2025_01_20_12_43_45.pdf",
         note="Tribhuvan University's own printed copy, titled \"…सम्बन्धी नियम, २०५०\", with amendments up to 2080/03/12: "
              "the text in force when an older judgement was decided may differ."),
    # 2026-12-16: the Supreme Court's own site (its pages /web/courtrules and /web/legalmaterials)
    dict(title="पुनरावेदन अदालत नियमावली, २०४८", kind="regulation", structure="numbered", source="supremecourt.gov.np",
         label="supremecourt.gov.np (Supreme Court of Nepal)", page="https://supremecourt.gov.np/web/courtrules",
         pdf="https://supremecourt.gov.np/web/index.php/../assets/downloads/Appaliate_Nimawali.pdf",
         note="The Supreme Court's printed copy, with the amendments up to 2067-04-03. The उच्च अदालत नियमावली, २०७३ "
              "(2073-06-12) repealed these rules (its नियम १७१)."),
    # The rules as first published. lawcommission.gov.np has the amended text, from which the first amendment
    # (2075-05-01) took out the whole परिच्छेद ६, नियम ५१-६५: only those are marked here, and they are shown only when
    # the current file has no such नियम (match._resolve).
    dict(title="उच्च अदालत नियमावली, २०७३", kind="regulation", structure="original", source="supremecourt.gov.np",
         label="supremecourt.gov.np (Supreme Court of Nepal): Nepal Gazette, खण्ड ६६ संख्या ३२, २०७३-०६-१२, as first published",
         page="https://supremecourt.gov.np/web/courtrules", sheet=2, gutter=375,
         pdf="https://supremecourt.gov.np/web/index.php/../assets/downloads/high_court_niyamawli.pdf",
         note="A scan of the Nepal Gazette with no text to read: NajirKosh marked where नियम ५१-६५ start by hand.",
         repealed_on="2075-05-01", top=50, bottom=544,
         sections=[("51", 25, 235), ("52", 25, 321), ("53", 25, 393), ("54", 25, 422), ("55", 26, 423), ("56", 27, 325),
                   ("57", 28, 52), ("58", 28, 167), ("59", 28, 349), ("60", 28, 394), ("61", 28, 451), ("62", 29, 54),
                   ("63", 29, 126), ("64", 29, 398), ("65", 30, 243)],
         end=(30, 318)),
    dict(title="लेखापढी व्यवसायी सम्बन्धी नियमावली, २०५१", kind="regulation", structure="manual", source="supremecourt.gov.np",
         label="supremecourt.gov.np (Supreme Court of Nepal): the Nepal Bar Council's signed copy",
         page="https://supremecourt.gov.np/web/legalmaterials",
         pdf="https://supremecourt.gov.np/court/public/media/2026_04/0f069413d5a3b98dc5cfb91439e1eb18.pdf",
         note="A scan of the Bar Council's signed copy, amended up to 2083-01-09, with no text to read: NajirKosh marked where "
              "each नियम starts, and which have amendment footnotes, by hand. The अनुसूची are not mapped.",
         amended=["2058-09-14", "2083-01-09"], marks={"7": 2058, "*": 2083}, top=40, bottom=772,
         sections=[("1", 0, 141), ("2", 0, 238), ("3", 0, 541), ("3क", 1, 341), ("3ख", 1, 683), ("3ग", 2, 357), ("4", 3, 47),
                   ("5", 3, 293), ("5क", 4, 102), ("6", 4, 257), ("7", 5, 245)],
         end=(5, 336)),
]
SUPPLIED_DIR = os.path.join(store.DATA, "supplied")   # files given by hand, not downloaded (kept under data/, not in git)
# Links checked and not added (2026-12-02):
#  - moljpa.gov.np .../356c6334-...pdf is भूमि सम्बन्धी ऐन, २०२१, which lawcommission.gov.np already has.
#  - lawcommission.gov.np/content/12213 (बैङ्किङ्ग कसूर तथा सजाय ऐन, २०६४) was already downloaded; its citations
#    failed on a spelling variant (बैंकिङ कसुर), now matched.


def split_sheets(src_path, out_path, gutter=None):
    """A booklet printed two pages to a sheet: each sheet becomes its left and right page. The page content is
    not touched; each copy of the sheet is only cropped to one half.
    gutter: where to cut, when the fold isn't in the middle of the scan."""
    src = fitz.open(src_path)
    out = fitz.open()
    for pno in range(src.page_count):
        out.insert_pdf(src, from_page=pno, to_page=pno)
        out.insert_pdf(src, from_page=pno, to_page=pno)
    for i, p in enumerate(out):
        half = i % 2
        w, h = p.rect.width, p.rect.height   # as displayed
        cut = gutter or w / 2
        box = fitz.Rect(cut if half else 0, 0, w if half else cut, h) * p.derotation_matrix
        p.set_cropbox(box.normalize())
    out.save(out_path)


def index_manual(con, doc_id, path, e):
    """A scanned file: the section starts marked by hand in EXTRA (no text to read them from)."""
    doc = fitz.open(path)
    con.execute("DELETE FROM sections WHERE doc_id=?", (doc_id,))
    secs = e["sections"]
    for i, (label, pn, y) in enumerate(secs):
        pe, ye = secs[i + 1][1:] if i + 1 < len(secs) else e["end"]
        yr = (e.get("marks") or {}).get(label, (e.get("marks") or {}).get("*"))   # year of its latest amendment footnote
        con.execute("INSERT INTO sections (doc_id, label, ord, page, y0, page_end, y_end, marks, note) VALUES (?,?,?,?,?,?,?,?,?)",
                    (doc_id, label, i, pn, y, pe, ye, json.dumps([{"year": yr, "ord": None}] if yr else []), None))
    con.execute("UPDATE docs SET pages=?, indexed_at=?, amend_dates=?, sections_found=?, error=NULL WHERE id=?",
                (doc.page_count, __import__("datetime").datetime.now().isoformat(timespec="seconds"), json.dumps(e.get("amended") or []), len(secs), doc_id))


def entry(doc_row):
    return next((e for e in EXTRA if e.get("pdf") == doc_row["pdf_url"]), None)


def page_box(doc_row):
    """(top, bottom) of the text on a page of a hand-marked scan, or None."""
    for e in EXTRA:
        if e.get("structure") in ("manual", "original") and e["pdf"] == doc_row["pdf_url"]:
            return e["top"], e["bottom"]
    return None


def add_all(con, again=False):
    from . import parse, scrape
    from .match import fold, split_title
    have = {}
    for r in con.execute("SELECT title FROM docs WHERE source IN (?, ?)", (scrape.SOURCE, scrape.MOLJPA_SOURCE)):
        name, year = split_title(r["title"])
        have[(fold(name), year)] = r["title"]
    for e in EXTRA:
        if e.get("local"):
            e.setdefault("pdf", "supplied:" + e["local"])
        name, year = split_title(e["title"])
        if (fold(name), year) in have and e.get("structure") != "original":
            scrape.log("extra: skipped", e["title"], "- already on the main sites as", have[(fold(name), year)])
            continue
        cur = con.execute("SELECT * FROM docs WHERE pdf_url=?", (e["pdf"],)).fetchone()
        if not cur:
            con.execute("INSERT INTO docs (title, kind, source, pdf_url, content_url, category, first_seen, last_seen, extra, structure, sheet, source_label)"
                        " VALUES (?,?,?,?,?,?,?,?,1,?,?,?)", (e["title"], e["kind"], e["source"], e["pdf"], e["page"], "other government site",
                                                              scrape.now(), scrape.now(), e.get("structure"), e.get("sheet", 1), e["label"]))
            con.commit()
            cur = con.execute("SELECT * FROM docs WHERE pdf_url=?", (e["pdf"],)).fetchone()
        else:
            con.execute("UPDATE docs SET last_seen=?, title=?, kind=?, structure=?, sheet=?, source_label=?, content_url=? WHERE id=?",
                        (scrape.now(), e["title"], e["kind"], e.get("structure"), e.get("sheet", 1), e["label"], e["page"], cur["id"]))
        if not cur["file"]:
            if e.get("local"):
                with open(os.path.join(SUPPLIED_DIR, e["local"]), "rb") as f:
                    data = f.read()
            elif os.path.exists(os.path.join(SUPPLIED_DIR, "cache", hashlib.sha1(e["pdf"].encode()).hexdigest() + ".pdf")):
                with open(os.path.join(SUPPLIED_DIR, "cache", hashlib.sha1(e["pdf"].encode()).hexdigest() + ".pdf"), "rb") as f:
                    data = f.read()   # fetched by hand when the law was added (the big gazette scans)
            else:
                data = scrape.get(e["pdf"], binary=True)
            if not data or not data.startswith(b"%PDF"):
                con.execute("UPDATE docs SET error=? WHERE id=?", ("download failed or not a PDF", cur["id"]))
                con.commit()
                scrape.log("extra: FAILED", e["title"])
                continue
            name = scrape.safe_name(cur["id"], e["pdf"])
            path = os.path.join(store.PDF_DIR, name)
            with open(path, "wb") as f:
                f.write(data)
            if e.get("sheet", 1) == 2:
                split = path[:-4] + "_pages.pdf"
                split_sheets(path, split, e.get("gutter"))
                name = os.path.basename(split)
            con.execute("UPDATE docs SET file=?, sha256=?, bytes=?, fetched_at=?, error=NULL, indexed_at=NULL WHERE id=?",
                        (name, hashlib.sha256(data).hexdigest(), len(data), scrape.now(), cur["id"]))
            con.commit()
            cur = con.execute("SELECT * FROM docs WHERE id=?", (cur["id"],)).fetchone()
        if again or not cur["indexed_at"]:
            path = os.path.join(store.PDF_DIR, cur["file"])
            first = fitz.open(path)[0].get_text()
            note = "Its pages carry the Law Commission's header (www.lawcommission.gov.np): it is the Commission's own file, published on this site." \
                if "lawcommission.gov.np" in first else None
            if e.get("note"):
                note = e["note"]
            if e.get("structure") in ("manual", "original"):
                index_manual(con, cur["id"], path, e)
                con.execute("UPDATE docs SET note=? WHERE id=?", (note, cur["id"]))
            elif e.get("structure") == "scanned":
                doc = fitz.open(path)
                con.execute("DELETE FROM sections WHERE doc_id=?", (cur["id"],))
                con.execute("UPDATE docs SET pages=?, indexed_at=?, amend_dates='[]', sections_found=0, note=? WHERE id=?",
                            (doc.page_count, scrape.now(), note, cur["id"]))
            else:
                parse.index_doc(con, cur["id"], path, e["kind"], e.get("structure"))
                con.execute("UPDATE docs SET note=? WHERE id=?", (note, cur["id"]))
            con.commit()
        r = con.execute("SELECT sections_found FROM docs WHERE id=?", (cur["id"],)).fetchone()
        scrape.log("extra:", e["title"], "->", r[0], "sections")
