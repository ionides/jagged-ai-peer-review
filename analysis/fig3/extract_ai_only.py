"""
Extracts the AI-only findings (Comparator categories A = major, C = minor) for each AI
reviewer, using the reviewer's OWN finding title from its original review, not the
Comparator's one-line paraphrase (which is what ac_findings.txt contains).

How: for each project and reviewer, the original review's weakness sections are split
into findings (title + body). Every finding line in the Comparator's section for that
reviewer (categories A-D) is matched to one review finding by text similarity
(TF-IDF cosine, one-to-one assignment). The A and C ones are written out.

Output (one file per reviewer, same layout as consensus_misses.txt):
    ai_only_alex.txt, ai_only_charlie.txt, ai_only_doug.txt, ai_only_evan.txt
        [W21_PROJECT01|A]
        <reviewer's own finding title>

Usage:
    python extract_ai_only.py            # writes the four files + prints match quality
"""

import re
import glob
from pathlib import Path

import numpy as np
from scipy.optimize import linear_sum_assignment
from sklearn.feature_extraction.text import TfidfVectorizer

ROOT = Path(__file__).parent.parent.parent / "results"
REVIEWERS = ["Alex", "Charlie", "Doug", "Evan"]
OUT_DIR = Path(__file__).parent
MIN_SIM = 0.1

SECTION_START = re.compile(r"^#{2,3}\s+(?![\d\[*])[^\d]*?(weakness|major|minor|issues|points|concerns)", re.I)
SECTION_STOP = re.compile(r"^#{1,2}\s")
SKIP_BOLD = re.compile(r"^\*\*(severity|fix|suggested|evidence|location|why|impact|recommend"
                       r"|semester|project|skill|package|note)\b", re.I)


def comparator_findings(text, reviewer):
    """Finding lines (category A-D) in this reviewer's section of a comparator file."""
    for sec in re.split(r"\n## ", text)[1:]:
        if sec.split("\n")[0].strip() != reviewer:
            continue
        out = []
        for line in sec.split("\n"):
            m = (re.search(r":\s*([A-D])\s*[—–-]+\s*.+", line)
                 or re.search(r"^\s*-\s*.+:\s*([A-D])\s*$", line))
            if m and not line.strip().startswith("- Human Issue"):
                out.append((m.group(1), re.sub(r"^\s*-\s*", "", line).strip()))
        return out
    return []


def clean_title(s):
    s = re.sub(r"^#+\s*", "", s.replace("**", "").replace("`", "")).strip()
    s = re.sub(r"\s*\((CC-[^)]*|Error \d[^)]*|pomp-[^)]*)\)", "", s)      # Charlie's checklist codes
    s = re.sub(r"^\s*\[[\w.-]*\d[\w.-]*\]\s*", "", s)                                  # "[22.20.5] Title"
    s = re.sub(r"^\s*ID\s*[—–:-]\s*(?=\D)(?![\w.-]*\d[\w.-]*\s*$)", "", s)          # bare "ID — Title"
    s = re.sub(r"^\s*(ID:?\s*)?[\w.-]*\d[\w.-]*\s*(/\s*[\w.]*\d[\w.]*\s*)*([—–:|.)-]\s*|$)", "", s)  # numbers / IDs
    sev = r"(major|minor|moderate|critical|high|medium|low)( bug)?"
    s = re.sub(rf"^\s*[\[(]{sev}[\])]\s*[—–:-]?\s*", "", s, flags=re.I)       # leading [MAJOR] / (Minor)
    s = re.sub(rf"\s*[\[(]{sev}[\])]\s*$", "", s, flags=re.I)                   # trailing (Moderate)
    s = re.sub(r"\s*\|\s*severity:.*$", "", s, flags=re.I)
    s = re.sub(r"^\s*concern:\s*", "", s, flags=re.I)
    s = s.split(" | ")[0]                      # "Concern | Why it matters: ... | Severity" one-line layout
    return s.strip(" -—–:")


def headline(title):
    """Bullet-style findings have no separate title: keep the reviewer's own headline part
    (the label before ": ", else the first sentence)."""
    if len(title) <= 150:
        return title
    m = re.match(r"^(.{8,140}?):\s", title)
    if m:
        return m.group(1).strip()
    m = re.match(r"^(.{20,}?[.!?])\s", title)
    return m.group(1).strip() if m else title


def review_items(text):
    """Split the weakness sections of a review into (title, body) findings."""
    items, cur, on, in_code = [], None, False, False
    for line in text.split("\n"):
        st = line.strip()
        if st.startswith("```"):                  # skip fenced code (R comments look like headings)
            in_code = not in_code
            continue
        if in_code:
            if cur is not None:
                cur["body"] += " " + st
            continue
        if SECTION_START.match(st):
            on, cur = True, None
            continue
        if on and SECTION_STOP.match(st) and not SECTION_START.match(st):
            on = False
        if st == "---":
            cur = None                        # a "---" rule ends the current finding
        if not on or not st or st == "---":
            continue
        if re.fullmatch(r"\*\*[^*|]{1,60}:\*\*", st):  # sub-heading like "**Additional minor items:**"
            cur = None
            continue
        if st.startswith("|"):                    # table layout: | ID | Concern | Severity | ... |
            cells = [c.strip() for c in st.strip("|").split("|")]
            if len(cells) >= 2 and re.search(r"\d", cells[0]) and not set(cells[0]) <= set("-: "):
                cur = {"title": clean_title(cells[1]), "body": " ".join(cells[2:]), "bullets": False}
                items.append(cur)
            continue
        is_head = (st.startswith("###") or
                   (st.startswith("**") and not SKIP_BOLD.match(st)) or
                   re.match(r"^[-*]\s+\*\*", st) or re.match(r"^\d+\.\s+\S", st) or
                   (re.match(r"^[-*]\s+\S", line) and (cur is None or cur["bullets"])))
        if is_head:
            title = clean_title(re.sub(r"^[-*]\s+", "", st))
            if cur is not None and not cur["title"] and len(title) >= 4:   # "**ID: Misc-1**" then "**Concern:** ..."
                cur["title"] = title
                continue
            if len(title) < 4:                 # e.g. "**ID: 21.01.3 | Severity: Major**": title is next line
                cur = {"title": "", "body": "", "bullets": False}
                items.append(cur)
                continue
            cur = {"title": title, "body": "", "bullets": bool(re.match(r"^[-*]\s", st))}
            items.append(cur)
        elif cur is not None and not cur["title"]:
            cur["title"] = clean_title(st)
        elif cur is not None:
            cur["body"] += " " + st
    return items


def main():
    vec_fit = []
    jobs = []
    for f in sorted(glob.glob(str(ROOT / "comparator" / "comparator-*.md"))):
        proj = re.search(r"comparator-(W\d+_PROJECT\d+)", f).group(1)
        ctext = open(f).read()
        for rev in REVIEWERS:
            finds = comparator_findings(ctext, rev)
            rfile = ROOT / rev.lower() / f"{rev.lower()}-review-{proj}.md"
            items = review_items(rfile.read_text())
            jobs.append((proj, rev, finds, items))
            vec_fit += [t for _, t in finds] + [i["title"] + " " + i["body"] for i in items]
    vec = TfidfVectorizer(stop_words="english", sublinear_tf=True).fit(vec_fit)

    out = {r: [] for r in REVIEWERS}
    scores, unmatched = [], []
    for proj, rev, finds, items in jobs:
        if not finds:
            continue
        if not items:
            unmatched += [(proj, rev, t) for c, t in finds if c in "AC"]
            continue
        F = vec.transform([t for _, t in finds])
        I = vec.transform([i["title"] + " " + i["title"] + " " + i["body"] for i in items])
        sim = (F @ I.T).toarray()
        rows, cols = linear_sum_assignment(-sim)
        match = dict(zip(rows, cols))
        for k, (cat, ctext) in enumerate(finds):
            if cat not in "AC":
                continue
            if k not in match:
                unmatched.append((proj, rev, ctext))
                continue
            s = sim[k, match[k]]
            if s < MIN_SIM:                       # no real counterpart in the review: leave out
                unmatched.append((proj, rev, ctext))
                continue
            title = headline(items[match[k]]["title"])
            scores.append((s, proj, rev, ctext, title))
            out[rev].append((proj, cat, title))

    for rev in REVIEWERS:
        path = OUT_DIR / f"ai_only_{rev.lower()}.txt"
        rows = out[rev]
        with open(path, "w") as f:
            f.write(f"Total AI-only findings ({rev}): {len(rows)}\n\n")
            sem = None
            for proj, cat, title in rows:
                if proj[:3] != sem:
                    sem = proj[:3]
                    f.write(f"\n{'=' * 60}\n{sem}\n{'=' * 60}\n\n")
                f.write(f"[{proj}|{cat}]\n{title}\n\n")
        print(f"{rev}: {len(rows)} AI-only findings "
              f"(A={sum(c == 'A' for _, c, _ in rows)}, C={sum(c == 'C' for _, c, _ in rows)}) -> {path.name}")

    s = np.array([x[0] for x in scores])
    print(f"\nmatch similarity: median {np.median(s):.2f}, below 0.2: {(s < 0.2).sum()}; "
          f"left out (no counterpart in review): {len(unmatched)}")
    for u in unmatched:
        print("   left out:", u[0], u[1], u[2][:90])
    return scores, unmatched


if __name__ == "__main__":
    main()
