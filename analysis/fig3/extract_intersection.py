import re
import glob
from collections import defaultdict
from pathlib import Path

DATA_DIR = Path(__file__).parent.parent.parent / "results" / "comparator"
REVIEWERS = ('Alex', 'Charlie', 'Doug', 'Evan')

def get_semester(fname):
    fname = fname.lower()
    for sem in ['w21', 'w22', 'w24', 'w25']:
        if f'comparator-{sem}_' in fname:
            return sem.upper()
    return None

def parse_human_issues(text):
    m = re.search(r'## Human Issues\n(.*?)(?=\n## |\Z)', text, re.DOTALL)
    section = re.sub(r'\n-{3,}\s*$', '', m.group(1).strip())
    items = re.findall(r'^(\d+)\.\s+(.*?)(?=^\d+\.\s|\Z)', section, re.MULTILINE | re.DOTALL)
    return {int(num): ' '.join(body.split()) for num, body in items}

def parse_coverage(text):
    labels = defaultdict(dict)
    for sec in re.split(r'\n## ', text)[1:]:
        reviewer = sec.split('\n', 1)[0].strip()
        if reviewer not in REVIEWERS:
            continue
        for num, label in re.findall(r'- Human Issue #(\d+)\b[^\n]*?:\s*(covered|missed|contradiction)\b', sec, re.IGNORECASE):
            labels[int(num)][reviewer] = label.lower()
    return labels

all_items = []
counts_by_sem = defaultdict(int)
total_issues = 0

files = sorted(glob.glob(str(DATA_DIR / "comparator-*.md")))
for fpath in files:
    sem = get_semester(fpath)
    if not sem:
        continue
    project = re.search(r'comparator-(W\d+_PROJECT\d+)', fpath, re.IGNORECASE).group(1).upper()
    text = open(fpath).read()
    issues = parse_human_issues(text)
    coverage = parse_coverage(text)

    n_reported = int(re.search(r'out of (\d+) human issues', text).group(1))
    if len(issues) != n_reported:
        raise ValueError(f"{project}: read {len(issues)} human issues, report says {n_reported}")
    for num in issues:
        if set(coverage[num]) != set(REVIEWERS):
            raise ValueError(f"{project}: Human Issue #{num} lacks a coverage label from every reviewer")
    total_issues += len(issues)

    for num, issue_text in issues.items():
        if 'covered' in coverage[num].values():
            all_items.append((sem, project, issue_text))
            counts_by_sem[sem] += 1


print(f"Total human issues: {total_issues}")
print(f"Total covered by at least one reviewer (intersection): {len(all_items)}\n")
for sem in ['W21', 'W22', 'W24', 'W25']:
    print(f"  {sem}: {counts_by_sem[sem]}")

out_path = Path(__file__).parent / "intersection.txt"
with open(out_path, 'w') as f:
    f.write(f"Total intersection (human issues covered by at least one reviewer): {len(all_items)}\n\n")
    current_sem = None
    for sem, project, text in all_items:
        if sem != current_sem:
            f.write(f"\n{'='*60}\n{sem}\n{'='*60}\n\n")
            current_sem = sem
        f.write(f"[{project}]\n{text}\n\n")

print(f"\nFull list written to: intersection.txt")
