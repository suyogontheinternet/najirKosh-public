# NajirKosh — a short manual

NajirKosh turns the Supreme Court judgements published in Nepal Kanoon Patrika (ने.का.प.) into a map you can search and explore. It holds about 10,550 judgements (2015 to 2082 BS).

## Using it

- **First visit:** a short guided tour points out search, the key precedents and the graph. **Skip the guide** (or Esc) ends it, and it won't come back on its own. **Guided tour** in the **⋯** menu (top of the sidebar) plays it again.
- **Your place is kept:** the address bar holds your search, filters, view and the case you have open. Refresh, bookmark it, share it or press Back, and you return to the same place.
- **First visit after a quiet spell:** the site may take a minute or so to wake up. The first search can take a few seconds.

## How do I find the leading precedents on a topic?

1. Type the topic in the search box and press Enter. Devanagari, romanized Nepali and English all work: `जबरजस्ती करणी`, `jabarjasti karani` and `rape` find the same cases. A section works in any of these forms: `मुलुकी अपराध संहिता दफा २१९`, `criminal code section 219`, `Muluki Criminal Code 219`; `संविधान धारा १३३` and `constitution article 133` give the same result. Titles such as न्यायाधीश or Justice in front of a judge's name are ignored.
2. While you type, suggestion chips appear (TOPIC, ABOUT, judges, acts, cases). Clicking one is more precise than free text.
3. Under the search box, **Also searched** lists the other spellings and translations the search included. Click **×** on one that doesn't belong to search again without it (**restore** brings them back). A Devanagari word or phrase also finds the other spellings the judgements use (रजिष्ट्रेशन also finds रजिस्ट्रेसन, लागु औषध also finds लागू औषध, and a phrase written joined or apart). These show as **Also found as** chips, each with how many judgements it adds; **×** drops one. If a search finds almost nothing, **Did you mean …?** offers a common word one letter away.
4. When NajirKosh has the official text of the act or section you searched for, or your word is in the legal dictionary, a line under the search links straight to it. On najirkosh.com these need a free account; signed out, the line asks you to create one.
5. With 15 or fewer results, the graph shows only those matching judgements and nothing else. The search box on the welcome page works the same way as the one on the map, with the same suggestions; pressing Enter on an empty box opens the map.
6. If an English word isn't in the app's English–Nepali word list, it is searched only as typed. Since most judgements are in Nepali, that usually finds very little, so a note says so and suggests the Nepali or romanized word, or searching without that word.
7. **Recent searches** (on the start screen) repeats one of your last eight searches in one click.
8. The sidebar list **Key precedents for "…"** ranks the most relied-on decisions first. **Compact** (the default) shows one line per precedent: its नि.नं. and title, the year, bench and ने.का.प. issue, a dot in its case-family colour, and on the right how many cases in your topic cite it. **Detailed** adds the tags, the parties and the headnote. Your choice is remembered. The score counts how often cases in your topic cite it, how often the whole database cites it, gives a bonus for full and special benches, and ranks a judgement that itself contains your search words above one that is only cited by such judgements. Precedents that are cited but not downloaded yet are included (they are often the landmark ones); click one to see which cases cite it.
9. The graph shows the same precedents. Use the **Show top N** slider (5 to 100) at the top of the graph to draw more or fewer. Tick **all cases** to draw every matching case instead.
10. Click **Ratio only** under the search box to match only the ratio decidendi (मुख्य सिद्धान्त), not the full text.

**Stacking topics:** each search, and each topic, judge, act, institution or tag you pick from the suggestions, adds a dark pill under the search box instead of replacing the last one. The list and graph show cases matching **all** the pills. Switch to **any** to see cases matching at least one, or **clear** to start over. Click a pill to remove just that one. For example, search `jabarjasti karani`, then `nabalik`, then pick the judge सुशीला कार्की: the cases on all three. The pills stay in the address, so a refresh or bookmark keeps them.

Your active search and filters show as chips under the search box; click a chip to remove it.

## How do I open a case by its number?

Type the decision number (नि.नं.) in any form: `७९२३`, `7923`, `नि.नं. ७९२३`, `ni.no. 7923`, `#7923`, or a full citation like `ने.का.प. २०६५ अङ्क १ नि.नं. ७९२३` / `NKP 2065 #7923`. Press Enter to open it. `nkp 2075 anka 5` lists a whole issue.

## Reading a case: the details panel

Click any case (in the list or on the graph) to open its panel on the right.

- **Header:** नि.नं., title, and the case tags: area of law, the main issues, the main law, procedure and outcome, and signals such as "नजिर · 14 पटक उद्धृत" (cited 14 times). **↗** opens the original on nkp.gov.np.
- Under the title: **Copy citation** copies it in the usual form, for example `दिपक रावल वि. नेपाल सरकार, ने.का.प. २०७५, अङ्क ५, नि.नं. १०००७`.
- **पक्ष · Parties** and **Ratio decidendi · मुख्य सिद्धान्त**, with **Copy** to copy the principle with its citation. Every party on each side is listed (four in full, the rest under "+N more"); about 21 decisions say "No parties on the source page" because nkp.gov.np gives none.
- Tabs: **Summary** (outcome, bench/इजलास as nkp.gov.np lists it, with the judgement's own wording when it differs, dates in BS and AD, case type, topics, principle tags), **Precedents** (↗ cases it cites, ↙ cases citing it), **Judges**, **Laws** and **Institutions**.
- **Laws:** click an act or section to see the exact passages where this judgement cites it. From there you can open every case that cites that section. A दफा, धारा or नियम in the text belongs to the law named closest before it. When that law isn't one NajirKosh recognises, or can't have that kind of section (a constitution has धारा, not दफा), the section is left unlinked and shown with a dashed underline rather than tied to a guess.
- **Official text of the section:** below those passages is the section itself, from the Nepal Law Commission's official file (lawcommission.gov.np; for a law it doesn't list, another government site, named with the text). It is shown as an image of the official page, exactly as published, with the file's date, its amendment dates and a link to the PDF. Anything doubtful (for example a version that may differ from the one in force when the case was decided) is marked **Uncertain**, and a law or section that can't be found says **information unavailable** instead of a guess. An act's own page also shows its प्रस्तावना (preamble) and प्रारम्भिक (preliminary) chapter.
- **Which constitution?** Judgements often write just "संविधान" or "नेपालको संविधान" (the official name of both the 2019 and the 2072 constitution). The app works out which one is meant from the year if given, words like "उक्त" or "तत्कालीन", the constitution named just before, the article number, and the decision and filing dates. These are listed under the full name (for example नेपालको संविधान, 2072) with an **inferred** mark. Hover over the mark to see the original wording and the reason. Only near-certain readings are resolved: the year, the article number existing in only one constitution, "उक्त/सो संविधान" right after a named one, the same sentence as a named one, "नेपालको संविधान" when the judgement never names the other constitution of that name, or a judgement that names only the constitution in force when it was decided. Anything that could be wrong appears as **संविधान (अनिश्चित)** with an **uncertain** mark instead of a guess. Search understands "constitution 2015", "interim constitution", "संविधान २०४७" and "sambidhan 2072".
- **Read full judgement** shows the text with an index of the precedents it cites and the passages later cases quote.
- Click a judge, act or institution anywhere to open its own page, with all its cases.
- **Esc** or **×** closes the panel.

## Legal dictionary: what does this word mean?

NajirKosh includes the Nepal Law Commission's **कानूनी शब्दकोश** (first edition, २०८२), with about 6,900 entries.

1. Select a word or phrase anywhere, for example in a judgement's full text, and press the black **शब्दकोश** chip that appears beside it. You can also press **D**, or click **श** at the top of the sidebar, and type a word in Nepali or English.
2. The entry is shown exactly as the dictionary prints it, with the page number. **see the page ↗** opens that page of the official PDF so you can check it.
3. How the word was found is always shown:
   - **Exact.** The word, or one of its spellings (अंश/अंस), or its English term, is an entry.
   - **Entry found inside your selection.** For a longer selection, every entry inside it is shown (जबरजस्ती करणी गरेको → जबरजस्ती करणी).
   - **Uncertain match.** The word itself isn't an entry, so an ending such as -को, -ले, -मा or -हरूलाई was removed to find one (अदालतको → अदालत). Check that it's the word you meant.
   - **Not in the Law Commission dictionary.** NajirKosh never writes a definition of its own. Similar spellings may be listed as "possibly", but they are not a match. Click one to read it.

A few characters in the PDF can't be read as letters. They show as **[?]**, so check the page for those.

## Focus view: one case and everything around it

Click **◎ Focus** in a case panel (or double-click a node) to see that case at the centre, with its judges, laws, institutions and citations arranged around it. Hover a neighbour to see how it relates to the centre case; click an act or section there to see the passages citing it. **← Back** or **Esc** returns to where you were.

## Reading the graph

- **Hover** any node for a card with its title, citation and key details.
- Circles are downloaded cases; dashed circles are older precedents that are cited but not downloaded. Red arrows are citations. Open **Key** (bottom left) for the full legend.
- Labels show the case title. When several cases on screen have the same title (a dozen "जबरजस्ती करणी" on a topic search), they show the parties instead, so you can tell them apart.
- In the **all cases** view only the best-connected cases carry a नि.नं. tag at first; zoom in to see more.
- Drag to pan, scroll to zoom, drag a node to move it. **⌖** (or **C**) recentres; **⛶** (or **F**) goes fullscreen.
- **⟨** (or **S**) hides the sidebar for more room.
- **◐** (top right of the graph, next to Group by) switches between the paper (light) and ink (dark) themes.
- **Aa** (top of the sidebar) sets the text size: **A−** / **A+** from 85% to 150%, **reset** for the default (108%, slightly larger than the old normal size). It scales the sidebar, the case panel, the boxes on the graph, the hover card and the graph labels. **Ctrl +**, **Ctrl −** and **Ctrl 0** do the same from the keyboard. Your choice is remembered in this browser. In a window narrower than about 1100 px the size stops at 125% so the graph keeps room.

## Group by: how do cases cluster?

Open **Group by** (top right of the graph) and tick one or more factors: Citations · नजिर, Case type · किसिम, Category · विषय, Procedure · कार्यविधि, Bench · इजलास, Outcome · फैसला, Judge · न्यायाधीश, Act · ऐन, Section · दफा, Institution · संस्था, Principle & issue · सिद्धान्त (the doctrine tags plus the legal-issue tags such as निजी आर्जन or अंश चलन), Decision year · साल. A line under the choices says how many groups formed; inside a focus view grouping is paused until you go Back.

- **Weight strength** makes well-connected cases bigger and heavier. **Cluster pull** draws cases more tightly to their group's label. *Motion* adds a slow rotation.
- Cases that belong to no cluster are faded so the groups stand out.
- **Click** a cluster to open its summary. **Double-click** it to focus on only that cluster; **Esc** returns.
- **Cluster table** lists every cluster with its size, cohesion, years, outcomes, the features that set it apart, its most-cited precedent and judges. Sort it.
- **Split by…** on any cluster regroups just that cluster's cases by another factor (for example, a rape cluster split by Judge). A breadcrumb lets you step back up.
- The Group by box folds away when you click anywhere outside it.
- **Collapse all clusters** shows each cluster as a single bubble; **Clear grouping** turns it off. A highlight (a colour-key row, or a hovered or selected case) still shows on bubbles: a wedge for the share of highlighted cases and a count such as "12 / 340"; bubbles with none step back.

## Filters and colours

Click **Filters** under the search box. The box that opens has the decision-year slider (**साल · Year** opens it too), then the filters used most: act, section (दफा/धारा), judge, case type and इजलास. **More filters** adds विषय, outcome, institution, principle tag and an exact date range (BS, e.g. 2078/01/01). **Filters · 2** shows how many are on; **Clear filters** removes them and keeps your search. The इजलास list has the same 11 bench types as nkp.gov.np's own search, in its own words: संयुक्त इजलास, डिभिजन वेन्च इजलास, फूल बेन्च इजलास, पूर्ण इजलास, विशेष इजलास, एकल इजलास, एक न्यायाधीशको इजलास, सिङ्गल बेञ्च इजलास, वृहद पूर्ण इजलास, स्पेशल बेञ्च इजलास and तीन न्यायाधीशको इजलास. The older names (डिभिजन, फूल, स्पेशल and सिङ्गल बेञ्च) stay separate from the newer ones, as they are on the site. A few cases are listed under one bench type on nkp.gov.np while the judgement itself names another. Those are marked **uncertain**, and the case shows both.

**Graph options** (bottom left of the graph, next to **Key**) sets how the graph is drawn:

- **Colour cases by:** Case family, Procedure, Case type, Bench, Outcome or Edition year.
- **Case family colours are fixed:** the 45 case types are grouped into six families, always the same colour in every view and in both themes. Cool colours are civil and public law (blue: public law & writs, green: land & property, light blue: family & succession, pink: contract, debt & business); warm colours are crimes (red-orange: violent & personal crime, gold: financial & other crime). The exact case type is in the tooltip and the case panel.
- **Hollow rings:** a ring with a pale centre means the case type was only guessed from the headnotes, so check it. A grey ring means the case has no case type.
- **Colour key:** open **Key** at the bottom left. The top lists every colour in the view with its number of cases. Click a row to highlight those cases; click it again, or click the background, to clear. Key and Graph options fold away when you click anywhere outside them.
- **Links between cases:** citations, and links between cases that share a judge, section, act, institution or principle tag. In the top-N view these link the key precedents; in the **all cases** view, every case shown. *Older precedents they cite* and *Hide non-matching cases* change only the all-cases view, so they are greyed out elsewhere.
- **Hide non-matching cases** (otherwise they are dimmed) and how many NKP issues count as "recently published".
- **Reset everything** (in the **⋯** menu) starts over.

## Keyboard shortcuts

| Key | Does |
| --- | --- |
| Enter | Run the search / open the highlighted case |
| Esc | Back out of Focus or a cluster, or close the panel |
| S | Show or hide the sidebar |
| F | Fullscreen graph |
| C | Recentre the graph |
| D | Open the legal dictionary |

## A word of caution

Tags, judges, acts and principles are extracted automatically and may be incomplete. Different spellings of the same judge or act (for example `धनेन्द्र्रबहादुर सिंह` and `धनेन्द्रबहादुर सिंह`) are merged into one name automatically, which can very rarely join two names that only look alike. Always check the original judgement (↗) before you rely on it.
