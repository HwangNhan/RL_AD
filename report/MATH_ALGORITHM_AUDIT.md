# Math and algorithm audit — final reviewed report

All 17 display equations are Word equations (OMML, Cambria Math), produced from LaTeX through MathML and the Office converter, and each was checked in the rendered PDF. A post-processing step wraps every case/array brace in an OMML delimiter so that it stretches over all rows. A notation table (Table 4, Section 3.4.1) fixes the symbols used in Chapters 3–5. “Verified against” names the implementation unit or result that was read; no result was recomputed.

## Equations and notation

| Item | Original issue | Corrected notation / logic | Verified against | Status |
|---|---|---|---|---|
| Symbol dictionary | none; `d` used for the detection flag and the shortest distance, `e` for the episode and the edge | Table 4: S, s = (x, F, δ), h, κ(s), A_task, A_real(s), C(s), P(s′∣s,a), p_s, p_f, p_d, R, H, γ, π, V^π, V*, Q(κ,a), α_n, n, c, ε_k, d*, P(goal), P(detected), ρ_π(e), ΔV, ΔP_goal, d*_−e, B, X* | Chapters 3–5 | fixed |
| Eq. 3.2 decision key | `d` | κ(s) = (sort(x), sort(F), δ) | environment decision key | fixed |
| Eq. 3.3 action mask | `t < H` with t undefined; `\qquad` dropped, text merged (“Fif”) | A_real(s) = {a ∈ A_task : pre_a(x)} \ F if δ = 0, h > 0, ¬goal(x) | legal-action function of the environment | fixed |
| Eq. 3.4–3.5 transitions | brace not stretched; flag `d` | p_s + p_f + p_d = 1, p_f, p_d ~ U(0, 0.2), p_s ≥ 0.6; successor with δ ∈ {0, 1}; failed action added to F; detection terminal | transition model, manifest generator | fixed (rendering), semantics unchanged |
| Eq. 3.6 reward | did not say that it applies to real actions only | text added: STOP, horizon exhaustion and dead ends add no reward; net values −1 / +99 / −1 / −51 / 0 / 0 in Table 5 | reward function and its guards | clarified, reward unchanged |
| Eq. 3.7 objective | T undefined | T = random number of real actions until termination, T ≤ H, γ = 1 | exact evaluator | fixed |
| Eq. 3.8 Q update | terminal handling and STOP implicit; italic “max” | κ = κ(s), κ′ = κ(s′); bootstrap term 0 at terminal s′ (terminal reward counted once); n is the count after the update; STOP gives r = 0 and a terminal s′; upright max | C5 trainer | fixed |
| Eq. 3.9 exploration | episode index `e` | ε_{k+1} = max(0.4, 0.9999389158169231 · ε_k), ε_1 = 1.0 | C5 frozen hyper-parameters | fixed (values unchanged) |
| Eq. 3.10–3.11 step size | episode `e`; brace not stretched | α_n = c/√n; c(k) = 0.5 for 1 ≤ k ≤ 50,000 and 0.1 for 50,001 ≤ k ≤ 200,000 | T2 phase function | fixed |
| Eq. 3.12 Dijkstra | spacing lost | arg min over paths of |p| (unit cost, fixed from s_0) | fewest-hop baseline | fixed |
| Eq. 3.13 Myopic Greedy | R(s, a, o) with an outcome as argument | R(s, a, s′_o), s′_o defined | Myopic Greedy v1 | fixed |
| Eq. 3.14 Bellman | `\Big\{` not converted (literal “\{”), `0_STOP`, wrapped line | V*(s) = max{0, max_{a∈A_real(s)} Σ P(s′∣s,a)[R + V*(s′)]}; 0 = value of STOP when allowed; V*(s) = 0 at terminal states stated in the text | exact solver | fixed |
| Eq. 3.15 counterfactual deltas | — | ΔV(e), ΔP_goal(e) as before | verifier | kept |
| Eq. 3.16 classification | “occupancy” without symbol; brace not stretched; too wide | four cases with ρ_π(e); ε = 10⁻⁹; d*_−e > H explained as full-model-proven unreachability; INCONCLUSIVE never a choke | verifier classifier | fixed |
| Eq. 3.17 fixed point | index k (clash with episodes); B, pre_a, eff_a undefined | X_{j+1} = X_j ∪ ⋃_{a∉B, pre_a(X_j)} eff_a; symbols defined; stated as monotone reachability closure, not a Bellman-contraction argument | full-model check of the verifier | fixed |
| Text subscripts | p_f, α_n, succ_a typed with underscores | real Word subscripts (italic base); generic X_{…}/X^{…} markup converted by the builder | — | fixed (0 underscore subscripts in the body) |

## Algorithms

All five algorithms are editable Word text (Consolas), with Input/Output, numbered lines, nesting indentation, ←, ∈, π, α, γ, ε, δ, and no file, function or constant names. Captions read “Algorithm n.” and are placed above the box.

| Item | Original issue | Corrected notation / logic | Verified against | Status |
|---|---|---|---|---|
| Alg. 1 Count-based Q-learning with reverse replay | Python-like syntax (`<-`, `in`, `trace.append`, `reversed`); STOP transition implicit | ties for exploration (seeded random) and exploitation (least n) kept; STOP gives r = 0, terminal; one reverse replay pass; ε decay with floor 0.4; UPDATE with α = c/√n and terminal handling | C5 trainer and frozen hyper-parameters | rewritten, semantics preserved |
| Alg. 2 Task build with H = 8 | no Input/Output; function names | identity → conservative goal slice → profile mask → fewest-hop witness (BFS) → statuses “no path within horizon” / full-model replay / “goal already satisfied” → universe → manifest → valid task | fixed-horizon task build | rewritten, order identical to the implementation |
| Alg. 3 T2 phase switch | constant names in capitals | b = 50,000, c₁ = 0.5, c₂ = 0.1, N = 200,000; c a pure function of k; nothing reset; checkpoint digests | T2 trainer | rewritten |
| Alg. 4 Exact evaluation | “Source: simplified from goal_a_v3/exact.py”; indicators returned at the terminal state; STOP handling and dead end vague | terminal state returns zeros; P(goal) and P(detected) accumulated on the transition (g, d ∈ {0,1}); terminal successor contributes zeros, so a terminal reward is counted once; STOP evaluated first and replaced only by a strictly greater value; dead end returns zeros; memoization on κ(s) explained below the box; exact enumeration, not Monte Carlo; illegal action, state limit and deadline end in an error, never in a value | exact solver/evaluator (one procedure for π and for DP) | corrected and rewritten |
| Alg. 5 Verification of one edge | function names in the caption; “(V′, P′) = (0, 0)” check | fresh copy with e removed; reachable → witness replay on the full model, else INCONCLUSIVE; HIGH-IMPACT if ΔP > ε, ΔV > ε or d′ > d*; else HOTSPOT ONLY (occupancy > 0) or NO MEASURED EFFECT; unreachable → least fixed point, otherwise bounded BFS ≤ 20,000 states; INCONCLUSIVE if a path is found, a limit is hit or P′(goal) > ε; timeouts and non-finite metrics INCONCLUSIVE | verifier counterfactual, full-model check and classifier | corrected (P′(goal) ≤ ε is the actual check) and rewritten |

Leading spaces inside the algorithm boxes are deliberate nesting indentation (22 lines); there are no other repeated spaces in the body.
