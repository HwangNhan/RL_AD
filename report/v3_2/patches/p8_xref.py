"""Cross-references whose target section moved in v3.2 (threats 5.8 -> 5.7, resource gate 3.9.3 -> 3.9.4,
system validation 4.12.3 -> 4.12.4). Each replacement carries enough context to be unique."""
from mdpatch import rep

X = 'Cross-reference updated after the section renumbering.'
rep('CHAPTER_1_DRAFT.md', 'Section 5.8 discusses the resulting threats', 'Section 5.7 discusses the resulting threats', X, '1.6.2')
rep('CHAPTER_2_DRAFT.md', 'feasible only for small task universes (Section 3.9.3)', 'feasible only for small task universes (Section 3.9.4)', X, '2.3.3')
rep('CHAPTER_3_DRAFT.md', 'partly a product of this construction (Section 5.8)', 'partly a product of this construction (Section 5.7)', X, '3.3.2')
rep('CHAPTER_3_DRAFT.md', 'level of monitoring (Section 5.8).', 'level of monitoring (Section 5.7).', X, '3.5.5')
rep('CHAPTER_3_DRAFT.md', 'The method has the following limitations. Section 5.8 discusses', 'The method has the following limitations. Section 5.7 discusses', X, '3.13')
rep('CHAPTER_3_DRAFT.md', 'clean-room smoke test check this (Section 4.12.3).', 'clean-room smoke test check this (Section 4.12.4).', X, '3.7.8')
rep('CHAPTER_3_DRAFT.md', 'The measured state of these controls is reported in Section 4.12.3.\n', 'The measured state of these controls is reported in Section 4.12.4.\n', X, '3.12.1')
rep('CHAPTER_3_DRAFT.md', 'The measured state of these controls is reported in Section 4.12.3, and the identifiers',
    'The measured state of these controls is reported in Section 4.12.4, and the identifiers', X, '3.12.4')
rep('CHAPTER_3_DRAFT.md', 'and the resource gate (Section 3.9.3) refuses tasks that are too', 'and the resource gate (Section 3.9.4) refuses tasks that are too', X, '3.8.3')
rep('CHAPTER_3_DRAFT.md', 'the resource gate refuses larger ones (Section 3.9.3).', 'the resource gate refuses larger ones (Section 3.9.4).', X, '3.13')
rep('CHAPTER_4_DRAFT.md', 'Cross-platform reproduction was not measured (Section 5.8).', 'Cross-platform reproduction was not measured (Section 5.7).', X, '4.2')
rep('CHAPTER_4_DRAFT.md', 'exact DP and exact verification feasible (Section 3.9.3).', 'exact DP and exact verification feasible (Section 3.9.4).', X, '4.3')
