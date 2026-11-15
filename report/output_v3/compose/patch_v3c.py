"""v3 final-review patch, round 3 (after the page-by-page check). Single-match replacements."""
import os
import sys

MD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EDITS = {
'CHAPTER_5_DRAFT.md': [
    ('T2 is at least as good as C5 on all 41 tasks and equals DP on 19 (C5: 11); it is significantly better on ACL and MIXED.',
     'At the level of task means, T2 is at least as good as C5 on all 41 tasks (30 wins, 11 draws) and equals DP on 19 (C5: 11); it is significantly better on ACL and MIXED, not on GPO (Holm p = 0.0625).'),
    ('Whether the schedule or the budget contributes more was not separated on those identities. The step-size conditions of stochastic approximation [10], [12] are therefore a practical concern, not only a theoretical one.',
     'Whether the schedule or the budget contributes more was not separated on those identities. The development rounds suggest that the step size matters in practice (Section 4.6), which is consistent with the conditions of stochastic approximation [10], [12], but this evaluation does not isolate its effect.'),
],
'APPENDIX_DRAFT.md': [
    ('The values in Table 9.?d are taken from the stored readiness record `outputs/review3/rl_goal_a_v4_t2_demo_readiness_v1/DEMO_READINESS.json`; the fallback row of Demo2 under C5 in the same record is 7 of 49 decisions.',
     'The values in Table 9.?d are taken from the stored Demo-readiness record (file `DEMO_READINESS.json` of the evidence package, Appendix A.2). In the same record, the C5 policy on Demo2 fell back in 7 of 49 decisions.'),
],
}
for name, pairs in EDITS.items():
    p = os.path.join(MD, name)
    s = open(p, encoding='utf-8').read()
    for old, new in pairs:
        if s.count(old) != 1:
            sys.exit(f'{name}: expected 1 match: {old[:80]}')
        s = s.replace(old, new)
    open(p, 'w', encoding='utf-8', newline='\n').write(s)
    print(name, len(pairs))
