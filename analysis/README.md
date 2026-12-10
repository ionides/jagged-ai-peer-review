# Analysis pipeline

## 1. Comparator assembly & raw metrics

Builds the per-project comparator reports, then the flat metrics table that everything else in this directory reads from.

1. **`assemble_comparator.py`**: Assembles each project's final `results/comparator/comparator-{SEM}_PROJECT{NN}.md` from the human-issues list and the four sub-reports. Copies each sub-report verbatim. Computes a combined summary table and per-reviewer metrics. Generates a `Cross-Reviewer Aggregation` section, which contains consensus misses and unique finds per reviewer. Run by the Comparator agent during step 3 of its workflow.
2. **`parse_comparator.py`**: Regex-parses the Counts tables and Coverage records directly out of the 72 assembled `comparator-*.md` files, producing `comparator_results.csv`.

**Output**: `comparator_results.csv`: one row per (semester, project, reviewer), 288 rows, with the A-F counts and derived metrics (Human Overlap, AI-Unique Rate). `ms.qmd` read this file for all other figures and statistics.

## 2. Figure 3: theme categorization (`fig3/`)

Classifies three sets of findings into six themes and produces Figure 3 (`fig-themes`) and Table 5 (`tbl-themes`). All files are in `analysis/fig3/`.

| Set | Contents | Input file | n |
|:----|:---------|:-----------|--:|
| A | Human issues missed by all four agents | `consensus_misses.txt` | 271 |
| B | Human issues covered by at least one agent | `intersection.txt` | 294 |
| AI-only | Findings an AI agent raised that the human did not (A/C), one file per agent | `ai_only_{alex,charlie,doug,evan}.txt` | 895 / 877 / 949 / 620 |

1. Extracting directly from Comparator results (`results/comparator/comparator-*.md`):
   - `extract_consensus_misses.py`: Generates `consensus_misses.txt`, which contains human issues missed by all four reviewers.
   - `extract_intersection.py`: Generates `intersection.txt`, which compiles human issues marked covered by at least one reviewer.
   - `extract_ai_only.py`: generates `ai_only_*.txt`, which lists each agent's A/C findings. The title of the agent's finding was directly copied from the original review rather than from the Comparator's result, which was paraphrased. 
2. `classification.py`: The python code requires Claude Code CLI. Classifies the extracted txt files. Designate which set to classify by running `python classification.py --set {X}` where X can be either A (`consensus_misses.txt`), B (`intersection.txt`), `alex`, `charlie`, `doug`, or `evan`. The python code sends all comments of a set to a single fresh `claude -p` session (`claude-sonnet-4-6`, no tools, started from an empty folder). The comments are a numbered list in shuffled order (seed 2026). The prompt to the model is hard-coded into the python code, along with the definition of the six themes: Statistical interpretation, Model improvement direction, Argumentation / narrative, Presentation / visualization, Domain / data context, Technical / coding error. The model sees only the comments when classifying. Writes `categorized_setA.txt`, `categorized_setB.txt`, `categorized_ai_{agent}.txt`. Sometimes, the run may exceed Claude Code's default output limit, so we advise running with `CLAUDE_CODE_MAX_OUTPUT_TOKENS=64000 python classification.py --set {X}`. The `categorized_*.txt` files are the recorded output used in the paper. Repeated runs are not guaranteed to be identical due to AI run-to-run variance. 
3. `count_themes.py`: Counts the theme labels in every `categorized_*.txt` file in one run, writing `theme_counts_setA.csv`, `theme_counts_setB.csv`, `theme_counts_ai_{agent}.csv`, and `theme_counts_ai_all.csv` (the four agents summed).
4. `fig3.ipynb`: Draws `fig3_paper.png` (Set A, Set B, and all-agent AI-only, which is given in the paper as Figure 3) and `fig3_ai_by_agent.png` (AI-only findings per agent).

Output: `theme_counts_setA.csv`, `theme_counts_setB.csv`, `theme_counts_ai_all.csv`, read by `ms.qmd` for Figure 3 and Table 5.

## 3. Figure 4: AI-unique findings matrix

Produces the per-agent matrix of AI-unique (A/C) findings (`fig-matrix`)

1. **`matrix_comparison.py`**: Generates `matrix_comparison.png`. Per-agent "X.X/proj" counts (blocks 2-4) are computed directly from `comparator_results.csv`. The row labels were chosen by asking Claude to identify the most commonly recurring themes among each agent's AI-unique (A/C) findings, and are hard-coded rather than regenerated per run, since repeated LLM categorization is not guaranteed to reproduce identical groupings. The full list of each agent's A/C findings is in `fig3/ai_only_*.txt`. 

**Output**: `matrix_comparison.png`: `ms.qmd`'s Figure 4 (`fig-matrix`)

## 4. Comparator Validation

Five projects were selected at random from each semester where matches made by the Comparator were manually read and evaluated as clear, disputable, or incorrect. **`Comparator_Validation_Results.md`** records these per-reviewer counts with matches specifically cited for every disputable or incorrect matches. 
