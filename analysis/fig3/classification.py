"""Fig 3 theme classification: single pass per set,
the same method as the original Fig 3.

All comments of ONE set go to ONE fresh `claude -p` session (claude-sonnet-4-6, no tools),
started from an empty folder, as a numbered list in shuffled order (fixed seed). Each set
is a separate pass. The model sees only the numbered comments: no file names, set names,
project tags, or other sets.

Sets (inputs in this folder):
    A        consensus_misses.txt    human issues missed by all four agents (271)
    B        intersection.txt        human issues covered by at least one agent (294)
    alex, charlie, doug, evan        ai_only_{reviewer}.txt, AI-only findings (made by extract_ai_only.py)

Writes (count with count_themes.py):
    categorized_set{A,B}.txt
    categorized_ai_{reviewer}.txt

Usage:
    python classification.py --set A     # B, alex, charlie, doug, evan
"""
import argparse
import json
import random
import re
import subprocess
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
SETS = {
    "A": HERE / "consensus_misses.txt",
    "B": HERE / "intersection.txt",
    "alex": HERE / "ai_only_alex.txt",
    "charlie": HERE / "ai_only_charlie.txt",
    "doug": HERE / "ai_only_doug.txt",
    "evan": HERE / "ai_only_evan.txt",
}
# Each pass starts claude from its own empty folder outside any project, so no project files
# (e.g. a CLAUDE.md) are loaded into the session.
RUN_DIRS = {
    "A": Path.home() / "fig3_runs" / "run_a",
    "B": Path.home() / "fig3_runs" / "run_b",
    "alex": Path.home() / "fig3_runs" / "run_c",
    "charlie": Path.home() / "fig3_runs" / "run_d",
    "doug": Path.home() / "fig3_runs" / "run_e",
    "evan": Path.home() / "fig3_runs" / "run_f",
}
MODEL = "claude-sonnet-4-6"
SEED = 2026
TIMEOUT = 3600                 

# Frozen prompt, sent word for word. {N} = number of comments, {COMMENTS} = the numbered list.
PROMPT_LIST = (
    "Below are {N} comments from peer reviews of student time series analysis projects. "
    "The projects use ARMA/GARCH-type models and partially observed Markov process models.\n"
    "\n"
    "Assign each comment to one of these six themes:\n"
    "\n"
    "1. Statistical interpretation: misreading or mischaracterizing statistical results\n"
    "2. Model improvement direction: what structural change would actually fix the problem\n"
    "3. Argumentation / narrative: coherence, motivation, logical consistency of the write-up\n"
    "4. Presentation / visualization: figures, tables, captions, formatting, numbers\n"
    "5. Domain / data context: subject-matter knowledge, data provenance, real-world meaning\n"
    "6. Technical / coding error: code or computation that does not do what the stated method says\n"
    "\n"
    "\n"
    "Reply with one line per comment, in the form \"comment number: theme name\", "
    "for example \"1: Statistical interpretation\". Write the theme name, not the theme number. "
    "Reply with nothing else.\n"
    "\n"
    "Comments:\n"
    "{COMMENTS}"
)

# The themes and definitions are read from the prompt, so they are written in one place only.
_THEME_LINES = re.findall(r"^\d+\. (.+?): (.+)$", PROMPT_LIST, re.MULTILINE)
THEMES = [name for name, _ in _THEME_LINES]
DEFINITIONS = [definition for _, definition in _THEME_LINES]
assert len(THEMES) == 6, THEMES


def load_issues(set_name):
    """[(tag, comment)] in file order. Tag is "W21_PROJECT01" (or "W21_PROJECT01|A" for AI-only)."""
    lines = SETS[set_name].read_text().splitlines()
    issues = []
    for i, line in enumerate(lines):
        m = re.fullmatch(r"\[(W\d+_PROJECT\d+(?:\|[AC])?)\]", line.strip())
        if m:
            issues.append((m.group(1), lines[i + 1].strip()))
    return issues


def normalize(answer):
    """The model's answer -> one of THEMES, or "UNPARSED"."""
    a = answer.strip().strip("*`\"'. ").lower()
    a = re.sub(r"^\d+\s*[.):]?\s*", "", a)
    a = re.sub(r"\s*/\s*", " / ", a)
    for t in THEMES:
        if a.startswith(t.lower()):
            return t
    return "UNPARSED"


def classify(prompt, run_dir):
    """One fresh claude -p session, no tools, started in run_dir. Returns (reply, model, cost)."""
    out = subprocess.run(
        ["claude", "-p", "--tools", "", "--model", MODEL,
         "--output-format", "json", "--no-session-persistence"],
        input=prompt, capture_output=True, text=True, cwd=run_dir, timeout=TIMEOUT,
    )
    data = json.loads(out.stdout)
    return (data.get("result", ""), ",".join(data.get("modelUsage", {}).keys()),
            data.get("total_cost_usd", ""))


def out_file(s):
    return HERE / (f"categorized_set{s}.txt" if s in ("A", "B") else f"categorized_ai_{s}.txt")


def write_categorized(s, issues_in_order, label):
    """Labels in source-file order, one `→ N. Theme` line per comment."""
    sep = "=" * 60
    lines = ["Theme definitions:"]
    lines += [f"{i}. {t} — {d}" for i, (t, d) in enumerate(zip(THEMES, DEFINITIONS), 1)]
    lines.append("")
    semester = None
    for idx, (project, comment) in enumerate(issues_in_order, 1):
        sem = project.split("_")[0]
        if sem != semester:
            lines += [sep, sem, sep, ""]
            semester = sem
        theme = label[idx]
        num = f"{THEMES.index(theme) + 1}. " if theme in THEMES else ""
        lines += [f"[{project}] {comment}", f"→ {num}{theme}", ""]
    lines.append("=== TALLY ===")
    lines += [f"{t}: {sum(v == t for v in label.values())}" for t in THEMES]
    lines.append(f"Total: {len(label)}")
    out = out_file(s)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", choices=list(SETS), required=True)
    s = ap.parse_args().set

    assert not out_file(s).exists(), f"{out_file(s).name} already exists: set {s} is done"

    issues = list(enumerate(load_issues(s), start=1))          # (idx, (tag, comment))
    random.Random(SEED).shuffle(issues)
    body = "\n\n".join(f"{pos}. {c}" for pos, (_, (_, c)) in enumerate(issues, 1))
    prompt = PROMPT_LIST.replace("{N}", str(len(issues))).replace("{COMMENTS}", body)

    RUN_DIRS[s].mkdir(parents=True, exist_ok=True)
    assert not any(RUN_DIRS[s].iterdir()), f"{RUN_DIRS[s]} is not empty"

    raw, model_used, cost = classify(prompt, RUN_DIRS[s])

    got = {}
    for line in raw.splitlines():
        m = re.match(r"\s*(\d+)\s*:\s*(.+)", line)
        if m and int(m.group(1)) not in got:
            got[int(m.group(1))] = m.group(2).strip()
    missing = [p for p in range(1, len(issues) + 1) if p not in got]
    if missing:
        print(f"Set {s}: FAILED, {len(missing)} comments missing from the reply "
              f"(first: {missing[:10]}). No txt file written.")
        return

    label = {idx: normalize(got[pos]) for pos, (idx, _) in enumerate(issues, 1)}
    txt = write_categorized(s, load_issues(s), label)
    unparsed = sum(v == "UNPARSED" for v in label.values())
    print(f"Set {s}: done ({len(issues)} labels, {unparsed} unparsed). Results in {txt.name}")
    print(f"  model: {model_used}, cost: ${cost}, finished: {datetime.now().isoformat(timespec='seconds')}")


if __name__ == "__main__":
    main()
