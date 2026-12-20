"""मुलुकी ऐन citations by महल and नं. in judgement text (2026-12-12, Suyog's examples from नि.नं. 11330).

The old pattern (extract.MAHAL_RX) only read "<name>को महलको 3 नं". Judgements also write:
    "अपहरण गर्ने तथा शरीर बन्धक लिनेको महलको 1 र 2 नं ।"     a list: every number is a citation
    "सोही ऐन महलको 3 नं", "सोही महलको 4 नं", "ऐ. महलको 13(1) नं"   the महल named just before
    "चोरीको 1 र 6 नं.", "ज्यान सम्बन्धीको 14 नं."             no word महल (only when the name is a real महल)
    "अ.बं. 202 नं."                                         अदालती बन्दोबस्तको महल
    "1 नं । एवं 3 (3) नं ।"                                   "नं ।" with a danda, then more numbers
    "चोरीको महलको दफा 1 र 3 नं."                             a महल's numbers called दफा (2026-12-20)
A महल name is matched against the 43 headings of the मुलुकी ऐन file the statute reader holds (statutes doc of
structure 'mahal'); a name that only matches by its ending is kept but marked uncertain, and so is a back
reference ("सोही महलको") to a महल named in an earlier paragraph.
"""
import re

from .statutes.match import fold, mahal_key

DEV = "ऀ-ॿ"
# "184क", "185 क" (a spaced letter only if it isn't the word र/व: "7 र 9" is a list)
NUM = r"\d{1,3}(?!\d)(?:[क-ह](?![ा-्ंँ])|\s[कखगघचछजझटठडढतथदधनपफबभमयलशसह](?![" + "ऀ-ॿ" + r"]))?(?:\s*\(\s*[\dक-ह]{1,3}\s*\))?"
SEP = r"\s*(?:,|र|तथा|वा|एवं|एवम्|अथवा)\s*"
# "नं", "नं.", "नं ।", "नम्बरले", "नं.बमोजिम"
NO = (r"(?:नं|नम्बर|न\.)(?=(?:ले|मा|को|का|बमोजिम|अनुसार|अन्तर्गत|बाट|विपरीत|बिपरीत)?(?:[^" + DEV + r"]|$))\.?")
# "184क., 185": a full stop after a number's letter is part of the number, not the end of the list (2026-12-16, नि.नं. 8820)
ITEM = NUM + r"(?:(?<=[क-ह])\s*\.(?=\s*(?:,|र\s|तथा|वा\s|एवं|" + NO + r")))?(?:\s*" + NO + r")?"
LIST = ITEM + r"(?:" + SEP + ITEM + r")*"
# अदालती बन्दोबस्त abbreviated: "अ.बं.", "अ.वं." (ब typed as व, in over 5,900 places, all missed until 2026-12-16,
# नि.नं. 8820), "अ.ब.", "अ।वं।", "अ वं."; without any dot only with its ं ("अवं 202"), since "अब" / "अव" is the word "now".
# "अ.वं. नं. 17": the नं may come first.
ABBR = (r"(?<![" + DEV + r"])(?:अ\s*[.।]\s*[बव]\s?ं?|अ\s?[बव]ं)\s*[.।]?\s*(?:को(?![" + DEV + r"]))?"
        r"(?:\s*(?:नं|नम्बर)\s*\.?(?=\s*\d))?")
# the head (महलको | <name>को | अ.बं.), the numbers, and the closing नं
CITE_RX = re.compile(r"(महल\s*(?:को|का)|(?<![" + DEV + r"])ऐ\s*[.।]\s*को|(?<!महल)(?<=[" + DEV + r".])(?:को|का)(?![" + DEV + r"])|" + ABBR + r")"
                     r"\s*\.?\s*(?:दफा\s*)?(" + LIST + r")\s*(" + NO + r")?")
MORE_RX = re.compile(r"(?:\s*।?" + SEP + r"|\s+(?=\d))(" + LIST + r")\s*" + NO)
BACK_RX = re.compile(r"(?<![" + DEV + r"])(?:सोही|सोहि|उक्त|ऐ\s*[.।]?|ऐजन|सो|यस|यसै|यही|उल्लिखित|उल्लेखित)\s*"
                     r"(?:(?:मुलुकी\s*)?ऐन\s*(?:को)?\s*,?\s*(?:(?:सोही|उक्त|ऐ\s*[.।]?)\s*)?)?$")
NUM_RX = re.compile(r"(?<!\d)(\d{1,3}(?!\d)(?:[क-ह](?![ा-्ंँ])|\s[कखगघचछजझटठडढतथदधनपफबभमयलशसह](?![ऀ-ॿ]))?)(?:\s*\(\s*([\dक-ह]{1,3})\s*\))?")
WORD_RX = re.compile(r"[" + DEV + r"]+\.?")

# the 43 headings of the मुलुकी ऐन file (statutes.match.mahal_key form), in case the statute store is absent
KEYS = {
    'अंसबंडा', 'अदल', 'अदालतिबंदोबस्त', 'अपहरणगर्नेतथासरिरबंधकलिने', 'अपुतालि', 'आगोलगाउने', 'आसयकरणि', 'इलाजगर्ने',
    'कल्याणधन', 'कागजजांच', 'किर्तेकागज', 'कुटपिट', 'खोटाचलन', 'गरिबकंाल', 'गुठि', 'घरबनाउने', 'चोरि', 'चौपाया',
    'चौपायाहराउनेरपाउने', 'जग्गाआबादगर्ने', 'जग्गापजनि', 'जग्गामिच्ने', 'जबरजस्तिकरणि', 'जमानिगर्ने', 'जिउमास्नेबेच्ने',
    'ज्यान', 'ज्यालामजुरि', 'ठगि', 'दंडसजाय', 'दानबकस', 'दामासाहि', 'धर्मपुत्रधर्मपुत्रि', 'पसुकरणि', 'प्रारंभिककथन',
    'बांकिनतिर्ने', 'बिहाबरि', 'बेरितसंगथुंदा', 'रजिस्ट्रेसन', 'लुटपिट', 'लेनदेनब्यबहार', 'लोग्नेस्बास्नि',
    'स्त्रिअंसधन', 'हाडनातामाकरणिगर्ने',
}
ALIAS = {fold("हाडनाता करणी गर्ने"): "हाडनातामाकरणिगर्ने", fold("हाडनाता करणी"): "हाडनातामाकरणिगर्ने",
         fold("अदालती बन्दोबस्त"): "अदालतिबंदोबस्त", fold("अपहरण तथा शरीर बन्धक लिने"): "अपहरणगर्नेतथासरिरबंधकलिने",
         fold("मानव अपहरण तथा शरीर बन्धक"): "अपहरणगर्नेतथासरिरबंधकलिने", fold("अपहरण तथा शरीर बन्धक"): "अपहरणगर्नेतथासरिरबंधकलिने",
         fold("अपहरण गर्ने र शरीर बन्धक लिने"): "अपहरणगर्नेतथासरिरबंधकलिने",
         fold("अदालती बन्दबस्त"): "अदालतिबंदोबस्त", fold("जबरजस्ती करण"): "जबरजस्तिकरणि"}
# spellings and short forms checked in the judgements (2026-12-16)
ALIAS.update({fold("दण्ड सजायँ"): "दंडसजाय", fold("दण्ड सजाँय"): "दंडसजाय", fold("लेनदेन"): "लेनदेनब्यबहार",
              fold("विवाहवारी"): "बिहाबरि", fold("विहेबारी"): "बिहाबरि", fold("दण्ड सजाए"): "दंडसजाय"})
ABBR_NAME = "अदालती बन्दोबस्त"
# "ज.मि.को 18 नं.", "ज.प.को 17 नं.", "दं.स.को 61 नं."
SHORT = {"जमि": ("जग्गामिच्ने", "जग्गा मिच्ने"), "जप": ("जग्गापजनि", "जग्गा पजनी"), "दस": ("दंडसजाय", "दण्ड सजाय"),
         "दंस": ("दंडसजाय", "दण्ड सजाय"), "डंस": ("दंडसजाय", "दण्ड सजाय")}
SHORT_RX = re.compile(r"(?<![" + DEV + r".])(?:[क-ह]ं?[िी]?ं?\s?\.\s?){2}$")
# "उक्त 2 नं.", "ऐ. 3 नं.", "सोही 4 नं.": a number of the महल named just before it in the same paragraph; not a form,
# a map sheet, a vehicle …
BARE_RX = re.compile(r"(?<![" + DEV + r".])(?:सोही|सोहि|उक्त|ऐ\s*[.।]|ऐजन)\s*(" + NUM + r")\s*" + NO + r"(?!\s*(?:को\s*)?(?:"
                     r"लगत|अनुसूची|फाँट|फांट|फारा|फार्म|कित्ता|नापी|गोश्वारा|प्रमाण|मोहि|मोही|मोटर|गाडी|सवारी|ट्रक|बस|फोन|"
                     r"वडा|वार्ड|प्रतिवादी|वादी|विपक्षी|दर्ता|चलानी|रसिद|पत्र|नोट|बुँदा|सिट|नक्सा|निवेदन|पुनरावेदक))")
STOP = {"मुलुकी", "ऐन", "ऐनको", "ऐन,", "को", "सोही", "उक्त", "ऐ.", "ऐ", "साबिक", "साविक",
        "मु.", "मु.ऐ.", "ऐ.को"}


def _loose(k):
    return k.replace("्", "").replace("ा", "").replace("र", "")


def match_name(cited, keys=KEYS):
    """(key, shortened) for a महल name as written, or (None, False)."""
    k = re.sub(r"(?:का|की)$", "", mahal_key(cited))
    if not k:
        return None, False
    k = ALIAS.get(k, k)
    if k in keys:
        return k, False
    same = [x for x in keys if _loose(x) == _loose(k)]
    if len(same) == 1:
        return same[0], False
    lk = _loose(k)
    if len(lk) >= 3:
        part = [x for x in keys if _loose(x).endswith(lk)]
        if len(part) == 1:
            return part[0], True
    if len(lk) >= 4:            # the start of a heading: "लेनदेनको" (लेनदेन व्यवहार), "धर्मपुत्रको"
        part = [x for x in keys if _loose(x).startswith(lk)]
        if len(part) == 1:
            return part[0], True
    return None, False


def name_before(text, pos, strict=False):
    """The महल named in the words right before pos: (key, name as written, shortened) or None.
    The shortest run of words that is a full महल name wins; a name matched only by its ending is a fallback."""
    words = WORD_RX.findall(text[max(0, pos - 90):pos])
    full = short = None
    for n in range(1, min(7, len(words)) + 1):
        run = words[-n:]
        if run[0] in STOP or run[0].endswith("।"):
            break
        cited = " ".join(run)
        k, shortened = match_name(cited)
        if k and not shortened:
            full = (k, cited, False)     # the shortest full name: "प्रतिवादीलाई ज्यानको" is ज्यानको, "र घर बनाउनेको" घर बनाउनेको
            break
        elif k and short is None and not strict:
            short = (k, cited, True)
    return full or short


def _numbers(text, a, b):
    out = []
    for m in NUM_RX.finditer(text, a, b):
        out.append((m.start(), m.end(), m.group(1).replace(" ", "") + ("(%s)" % m.group(2) if m.group(2) else "")))
    return out


def scan(text):
    """[(start, end, key, name, number, basis)] for every महल citation number, in text order.
    key/name are None when the महल isn't clear. basis: named | short (name matched by its ending: uncertain)
    | ref (सोही/उक्त/ऐ. in the same paragraph) | ref-far (an earlier paragraph: uncertain)
    | ref-bare ("उक्त 2 नं.", no word महल: uncertain) | unclear."""
    out, last = [], None          # last = (key, name, end)
    full = None                   # the last महल named by its name, not just "अ.बं." in passing
    shown = {}                    # key -> the name as first written in this judgement

    def back(pos):
        """The महल a "सोही / उक्त / ऐ. महलको" at pos means: the one named last in its paragraph; else the one last named
        by name ("अ.वं. 202" in an earlier paragraph is only a procedure cited in passing)."""
        if last and "\n" not in text[last[2]:pos]:
            return last[0], last[1], "ref"
        if full:
            return full[0], full[1], "ref-far"
        return None, None, "unclear"

    for m in CITE_RX.finditer(text):
        head, nums, closing = m.group(1), m.group(2), m.group(3)
        got_name = None
        if not re.search(r"\d", nums):
            continue
        closed = bool(closing) or bool(re.search(NO, nums))
        segs, end = [m.span(2)], m.end()
        # "चोरीको महलको दफा 1": the मुलुकी ऐन's number, called दफा. Only under a महल that is clear; "ऐ.को दफा 1" is another act's
        dafa = "दफा" in text[m.end(1):m.start(2)]
        more = MORE_RX.match(text, end) if closed else None
        if more:
            segs.append(more.span(1))
            end = more.end()
        if head.startswith("अ"):
            key, name, basis = "अदालतिबंदोबस्त", ABBR_NAME, "named"
        elif head.startswith("ऐ"):
            if dafa or not (closed and last):
                continue
            key, name, basis = back(m.start())
            if not key:
                continue
        elif head.startswith("महल"):
            pre = text[max(0, m.start() - 40):m.start()]
            got = None if BACK_RX.search(pre) else name_before(text, m.start())
            if got:
                key, name, basis = got[0], got[1], "short" if got[2] else "named"
                got_name = got[1]
            elif BACK_RX.search(pre) and last:
                key, name, basis = back(m.start())
            elif dafa:
                continue
            else:
                key, name, basis = None, None, "unclear"
        else:
            # "<name>को 1 नं": only a full महल name, and only with its नं
            if not closed:
                continue
            if dafa and not re.search(r"मुलुकी\s*ऐन", text[max(0, m.start() - 60):m.start()]):
                continue          # "चोरीको दफा 3 नं." could be the new codes' दफा
            sh = SHORT_RX.search(text[max(0, m.start() - 12):m.start()])
            sh = SHORT.get(re.sub(r"[\s.]", "", sh.group()).replace("ी", "ि")) if sh else None
            got = (sh[0], sh[1], False) if sh else name_before(text, m.start() + len(head), strict=True)
            if not got:
                continue
            key, name, basis = got[0], got[1], "named"
            got_name = got[1]
        if key:
            name = shown.setdefault(key, re.sub(r"\s*(?:को|का)$", "", name))
            last = (key, name, end)
            if not head.startswith("अ"):
                full = last
        found = [x for a, b in segs for x in _numbers(text, a, b)]
        if not found:
            continue
        # the first mark starts at the महल's name (or "महलको" / "अ.बं."), the last one takes in its "नं"
        lead = m.start(1)
        if got_name and not head.startswith("अ"):
            w = got_name.split()[0]
            at = text.rfind(w, max(0, m.start() - 100), m.end(1))
            if at >= 0:
                lead = at
        found[0] = (lead,) + found[0][1:]
        tail = end
        while tail > 0 and text[tail - 1].isspace():
            tail -= 1
        found[-1] = found[-1][:1] + (max(found[-1][1], tail),) + found[-1][2:]
        for s, e, n in found:
            out.append((s, e, key, name, n, basis))
    return _bare(text, out)


def _bare(text, out):
    """Adds the bare back references (BARE_RX): only after a महल number cited in the same paragraph, marked uncertain."""
    add = []
    i = -1
    for m in BARE_RX.finditer(text):
        while i + 1 < len(out) and out[i + 1][0] < m.end():
            i += 1
        if i < 0 or out[i][1] > m.start() or not out[i][2]:
            continue
        between = text[out[i][1]:m.start()]
        if "\n" in between or len(between) > 300 or re.search(r"दफा|धारा|नियम|अनुसूची", between):
            continue
        n = _numbers(text, m.start(1), m.end(1))
        if n:
            add.append((m.start(), m.end(), out[i][2], out[i][3], n[0][2], "ref-bare"))
    return sorted(out + add, key=lambda x: x[0]) if add else out


# one name per महल for the lists and links (the spelling judgements use most), so the 18 नं. of "अंशबन्डा", "अंश बण्डा" and
# "अंशवण्डा" is one entry; the text itself is always shown as written
TITLE = {
    "जिउमास्नेबेच्ने": "जिउ मास्ने बेच्ने", "जबरजस्तिकरणि": "जबरजस्ती करणी", "अदल": "अदल", "अंसबंडा": "अंशबण्डा",
    "अपहरणगर्नेतथासरिरबंधकलिने": "अपहरण गर्ने तथा शरीर बन्धक लिने", "इलाजगर्ने": "इलाज गर्ने", "जग्गामिच्ने": "जग्गा मिच्ने",
    "बेरितसंगथुंदा": "बेरीतसँग थुन्दा", "स्त्रिअंसधन": "स्त्री अंशधन", "दंडसजाय": "दण्ड सजाय", "हाडनातामाकरणिगर्ने": "हाडनातामा करणी गर्ने",
    "ज्यान": "ज्यानसम्बन्धी", "दानबकस": "दान बकस", "जग्गापजनि": "जग्गा पजनी", "ठगि": "ठगी", "अदालतिबंदोबस्त": "अदालती बन्दोबस्त",
    "कल्याणधन": "कल्याण धन", "चौपाया": "चौपाया", "बांकिनतिर्ने": "बाँकी नतिर्ने", "लुटपिट": "लुटपिट", "दामासाहि": "दामासाही",
    "बिहाबरि": "बिहावारी", "ज्यालामजुरि": "ज्याला मजुरी", "लोग्नेस्बास्नि": "लोग्ने स्वास्नी", "चौपायाहराउनेरपाउने": "चौपाया हराउने र पाउने",
    "जमानिगर्ने": "जमानी गर्ने", "खोटाचलन": "खोटा चलन", "पसुकरणि": "पशु करणी", "लेनदेनब्यबहार": "लेनदेन व्यवहार",
    "आसयकरणि": "आशय करणी", "गरिबकंाल": "गरीब कङ्गाल", "धर्मपुत्रधर्मपुत्रि": "धर्मपुत्र धर्मपुत्री", "आगोलगाउने": "आगो लगाउने",
    "प्रारंभिककथन": "प्रारम्भिक कथन", "गुठि": "गुठी", "अपुतालि": "अपुताली", "घरबनाउने": "घर बनाउने", "चोरि": "चोरी",
    "जग्गाआबादगर्ने": "जग्गा आवाद गर्ने", "रजिस्ट्रेसन": "रजिष्ट्रेशन", "कुटपिट": "कुटपिट", "किर्तेकागज": "कीर्ते कागज",
    "कागजजांच": "कागज जाँच",
}
PROCEDURE = "अदालतिबंदोबस्त"      # अदालती बन्दोबस्त: court procedure, cited in most cases whatever they are about


def cited(text):
    """The महल numbers a judgement surely cites (no back references read across paragraphs or without the word महल), as the stored lists name them: most cited first,
    the procedure rules (अ.बं.) after the rest."""
    from collections import Counter
    from . import brackets
    text = brackets.reading(text)          # "13930" read as "13(3)"
    n = Counter((key, num) for _, _, key, _, num, basis in scan(text) if key and basis in ("named", "ref", "short"))
    return [prov_name(TITLE.get(k, k), num) for (k, num), _ in sorted(n.items(), key=lambda x: (x[0][0] == PROCEDURE, -x[1]))]


def spans_of(text, name, num):
    """[(start, end)] where the judgement cites this number of this महल, uncertain readings included."""
    words = name.split()
    key = next((k for k in (match_name(" ".join(words[i:]))[0] for i in range(len(words))) if k), None)
    from . import brackets
    ascii_ = str.maketrans("०१२३४५६७८९", "0123456789")
    return [(s, e) for s, e, k, _, n, _ in scan(brackets.reading(text.translate(ascii_))) if key and k == key and n == num.translate(ascii_)]


def prov_name(name, num):
    """The provision as the app names it: "मुलुकी ऐन — चोरीको महल 1 नं." (statutes.match.MAHAL_RX reads it)."""
    return "मुलुकी ऐन — %sको महल %s नं." % (name, num)
