"""Final review: academic pseudocode for Algorithms 1-5 (numbered lines, nesting indentation, single spaces)."""
import re

A = {}
A['Algorithm 1:'] = '''Input: goal-filtered environment E, number of episodes N, coefficient schedule c(k), seed
Output: Q-table Q
 1: Q(κ, a) ← 0 for every pair (default value); n(κ, a) ← 0; ε ← 1.0
 2: for k ← 1 to N do
 3:     s ← initial state of E; τ ← empty trace
 4:     while s is not terminal do
 5:         C ← goal-filtered legal real actions of s, plus STOP if STOP is allowed
 6:         with probability ε: a ← arg min { n(κ(s), b) : b ∈ C } ▷ ties: seeded random choice
 7:         otherwise: a ← arg max { Q(κ(s), b) : b ∈ C } ▷ ties: smallest n(κ(s), b)
 8:         if a = STOP then r ← 0 and s′ is terminal
 9:         else sample the outcome of a (success, failure or detection) and obtain (r, s′)
10:         UPDATE(s, a, r, s′, c(k)); append (s, a, r, s′) to τ
11:         s ← s′
12:     for each (s, a, r, s′) in τ, in reverse order, do UPDATE(s, a, r, s′, c(k)) ▷ one replay pass
13:     ε ← max(0.4, 0.9999389158169231 · ε)
14: return Q

procedure UPDATE(s, a, r, s′, c)
15:     n(κ(s), a) ← n(κ(s), a) + 1; α ← c / √n(κ(s), a)
16:     y ← r if s′ is terminal, else r + max { Q(κ(s′), b) : b ∈ C(s′) } ▷ γ = 1
17:     Q(κ(s), a) ← Q(κ(s), a) + α · (y − Q(κ(s), a))'''
A['Algorithm 2:'] = '''Input: AD facts G, entry account u, target group g, dataset digest, profile ψ, manifest seed σ
Output: a valid task (d*, H, action universe, manifest, slice certificate) or a refusal status
 1: H ← 8; record the task identity (dataset, model, profile, u, g, H, σ)
 2: (G′, certificate) ← conservative goal slice of G for (u, g, H)
 3: G″ ← G′ with the technique families outside ψ masked
 4: w ← fewest-hop witness of Goal A in G″ within H ▷ breadth-first search, deterministic edge order
 5: if no witness exists then return status “no path within horizon”
 6: replay w on the unsliced full model ▷ the build stops with an error if the replay fails
 7: if w is empty then return status “goal already satisfied”
 8: (Aₜₐₛₖ, number of states) ← every action legal in some state reachable within H
 9: draw the failure and detection probabilities of every a ∈ Aₜₐₛₖ from the manifest seed σ
10: return the valid task with d* = |w|, H, Aₜₐₛₖ, the manifest and the certificate'''
A['Algorithm 3:'] = '''Input: goal-filtered environment E, seed, checkpoint set K
Output: Q-table Q and the digest of every checkpoint
 1: N ← 200,000; b ← 50,000 (phase boundary); c₁ ← 0.5; c₂ ← 0.1
 2: for k ← 1 to N do
 3:     c ← c₁ if k ≤ b, otherwise c₂ ▷ a pure function of k
 4:     run one episode of Algorithm 1 and its reverse replay with α = c / √n(κ, a)
 5:     ▷ Q, n, ε and the random-number streams carry over; nothing is reset
 6:     if k ∈ K then store a copy of Q and its SHA-256 digest
 7: return Q'''
A['Algorithm 4:'] = '''Input: environment E with horizon H; a deterministic policy π, or none for the DP optimum
Output: V(s₀), P(goal), P(detected), E[actions], P(stop)
 1: function EVAL(s) ▷ memoized on the decision key κ(s)
 2:     if κ(s) is memoized then return memo[κ(s)]
 3:     if δ = 1 or h = 0 or goal(s) then return (0, 0, 0, 0, 0) ▷ terminal state
 4:     if π is given then C ← {π(s)} ▷ STOP if π gives no action and STOP is allowed
 5:     else C ← {STOP if allowed} ∪ Aᵣₑₐₗ(s) ▷ STOP is evaluated first
 6:     best ← none
 7:     for each a ∈ C do
 8:         if a = STOP then m ← (0, 0, 0, 0, 1)
 9:         else
10:             m ← (0, 0, 0, 0, 0)
11:             for each outcome o ∈ {success, failure, detection} with pₒ(a) > 0 do
12:                 (s′, r, terminal, g, d) ← outcome o of a in s ▷ g, d ∈ {0, 1}: goal reached, detected
13:                 m′ ← (0, 0, 0, 0, 0) if terminal, else EVAL(s′)
14:                 m ← m + pₒ(a) · (r + V(m′), g + G(m′), d + D(m′), 1 + A(m′), S(m′))
15:         if best = none or V(m) > V(best) then best ← m ▷ only a strictly greater value replaces
16:     if best = none then best ← (0, 0, 0, 0, 0) ▷ dead end
17:     memo[κ(s)] ← best; return best
18: return EVAL(s₀)'''
A['Algorithm 5:'] = '''Input: original task environment E, baseline (V*, P*(goal), d*), candidate edge e, H = 8, ε = 10⁻⁹
Output: the class of e
 1: E′ ← fresh copy of E with e removed ▷ never an already modified copy
 2: d′ ← bounded shortest distance to Goal A in E′ within H
 3: if d′ exists then ▷ reachable in the sliced task
 4:     w′ ← shortest witness in E′; replay w′ on the unsliced full model with e blocked
 5:     if the replay fails then return INCONCLUSIVE ▷ slice and full model disagree
 6:     (V′, P′(goal)) ← exact DP on E′
 7:     if P*(goal) − P′(goal) > ε or V* − V′ > ε or d′ > d* then return HIGH-IMPACT EDGE
 8:     if the occupancy of e is positive for some method then return POLICY HOTSPOT ONLY
 9:     return NO MEASURED EFFECT
10: else ▷ unreachable in the sliced task
11:     X* ← least fixed point of all action effects on the full model with e blocked
12:     if Goal A ∉ X* then the proof is the fixed point ▷ unreachable for every horizon
13:     else run a bounded BFS within H on the full model (≤ 20,000 states)
14:         if it finds a path or exceeds the state limit then return INCONCLUSIVE
15:     (V′, P′(goal)) ← exact DP on E′
16:     if P′(goal) > ε then return INCONCLUSIVE
17:     return VERIFIED CHOKE'''

for f in ('CHAPTER_3_DRAFT.md', 'CHAPTER_4_DRAFT.md'):
    p = r'C:\Users\NguyenNhan\Desktop\A1\report\output' + '\\' + f
    s = open(p, encoding='utf8').read()
    for key, body in A.items():
        s, n = re.subn(r'(\n' + re.escape(key) + r'[^\n]*\n\n)```\n.*?\n```', lambda m: m.group(1) + '```\n' + body + '\n```', s, flags=re.S)
        if n:
            print(f, key, n)
    open(p, 'w', encoding='utf8').write(s)
