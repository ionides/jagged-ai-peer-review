"""
Counts the per-finding theme labels in the categorized_*.txt files (made by
classification.py) for Fig 3. One run writes csv files for set A, set B, for each 
ai reviewer and one aggregating all four agents. 

Usage:
    python count_themes.py
"""

import csv
import re
from pathlib import Path
from collections import Counter

D = Path(__file__).parent        
OUT = Path(__file__).parent             
AGENTS = ("alex", "charlie", "doug", "evan")


JOBS = {"setA": [D / "categorized_setA.txt"],
        "setB": [D / "categorized_setB.txt"]}
for a in AGENTS:
    JOBS[f"ai_{a}"] = [D / f"categorized_ai_{a}.txt"]
JOBS["ai_all"] = [D / f"categorized_ai_{a}.txt" for a in AGENTS]   # all agents summed

for name, input_files in JOBS.items():
    theme_order = None
    counts = Counter()
    for input_file in input_files:
        text = input_file.read_text()
        themes = [t.strip() for t in re.findall(r"^\d+\.\s+([^—\n]+?)\s+—", text, re.MULTILINE)]
        assert theme_order in (None, themes), f"{input_file.name} has different themes"
        theme_order = themes
        labels = re.findall(r"^(?:->|→)\s*\d+\.\s*(.+)$", text, re.MULTILINE)
        counts.update(label.strip() for label in labels)

    output_file = OUT / f"theme_counts_{name}.csv"
    with open(output_file, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["Theme", "Count"])
        for theme in theme_order:
            writer.writerow([theme, counts.get(theme, 0)])
