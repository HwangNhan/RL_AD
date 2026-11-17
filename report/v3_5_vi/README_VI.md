# Report v3.5, Vietnamese edition (2026-11-16)

Output: `report/RL_ADPath_Capstone_Report_v3_5_Final_Candidate_VI.docx` / `.pdf` (100 pages, all A4 portrait).
The English v3.5 Final_Candidate .docx was only read (front-matter base); it is unchanged.

Pipeline (run from A1): `python report/v3_5_vi/make_build_v35_vi.py` → `python report/v3_5_vi/build_v35_vi.py`
(needs the latex2mathml pylib on PYTHONPATH) → `python report/v3_5_vi/vi_postprocess_v35.py <build> <out>` →
`report/v3_2/word_update_pdf.ps1` → `python report/v3_5_vi/qa_v35_vi.py`.

- Sources: `md/*.md` (translated from `report/v3_5/md`), `front_vi_v35.py` (cover, abstract, acknowledgements, tables).
- Kept unchanged: every number (English decimal point), equations, citations, references (English bibliographic entries),
  code identifiers, algorithm pseudocode, quoted UI strings; the three RQs are given in Vietnamese with the verbatim English
  wording in parentheses.
- Diagrams and charts are the same images as in the English report (English labels); Figure 19 is the source PNG byte for byte
  (`word/media/image20.png`, SHA-256 ac209623…).
- QA (`qa_v35_vi.json`): 0 field errors, 0 unresolved labels, 0 English labels left, TOC/LOF/LOT page check 0 mismatches,
  references 26/0/0, decimal tokens identical to the English PDF (the two "missing" tokens 0.004 and 1.15 are present, followed
  by a full stop).
- Layout difference: the Appendix A.3 crop paragraph is worded more compactly than the English one (same content and file names)
  to avoid a near-empty page.
