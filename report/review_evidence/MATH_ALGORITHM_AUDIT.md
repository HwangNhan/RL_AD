# Mathematics and Algorithm Audit

## Equations

- 17 display equations are converted LaTeX → MathML → OMML (Word `MML2OMML.XSL`) and rendered in Cambria Math. The build reported 0 conversion failures.
- Numbering is (3.1)–(3.17).
- A symbol dictionary is in Table 5 (Notation used in Chapters 3–5). Every symbol in the equations is listed there or defined at first use.
- Scans of the final DOCX:
  - raw LaTeX: 0
  - underscore subscripts: 0
  - "<-" arrows: 0
- Visual checks (eq. 3.5 on p. 26 and the equations in §3.6 and §3.10):
  - braces are stretched;
  - case rows are aligned;
  - subscripts are correct.
- Corrected during the review:
  - lost `\\` row separators in eq. 3.16;
  - a dropped `\qquad`, replaced by explicit spacing.

## Algorithms

| No. | Title | Checked against | Form |
|---|---|---|---|
| 1 | Count-based tabular Q-learning with reverse replay (C5 family) | trainer (current code) | Input/Output, ←, ∈ |
| 2 | Research task build with a fixed horizon | task builder | Input/Output, ←, ∈ |
| 3 | Phase switch inside the single T2 training loop | T2 trainer | Input/Output, ←, ∈ |
| 4 | Exact evaluation of a deterministic policy π (and DP optimum) | evaluator / DP | Input/Output, ←, ∈ |
| 5 | Verification of one candidate edge | choke verifier | Input/Output, ←, ∈ |

- No file names, module names or identifiers in snake_case appear in the algorithms (scan: 0).
- Layout: academic pseudocode, with the algorithm content unchanged.
  - Times New Roman 11 pt; bold keywords (Input, Output, for, to, do, while, if, then, else, return, procedure, function).
  - Right-aligned line numbers; nesting by paragraph indents; italic ▷ comments; real subscripts.
  - Top and bottom rules only.
- Indentation no longer uses spaces (double-space scan: 0).
- Visually checked (previous revision) on the five algorithm pages, now pp. 32, 46, 47, 49 and 52: no mid-word breaks; wrapped lines hang under their statement.

- Revision 2: two raw notations in the prose of §3.6.5 were fixed. "Σ α_n² < ∞" became "Σ αₙ² < ∞", and "n^(−1/4)" was replaced by "the inverse fourth root of n". The scan now also checks caret notation.
