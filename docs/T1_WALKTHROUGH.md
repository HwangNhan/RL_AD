# T1 walkthrough — finite-horizon R1 and completion guards

Date: 2026-10-15 (Asia/Bangkok). **T1 gate passed.** T2 and later roadmap tasks
are not implemented by this change.

## Approved contract and implementation

R1 uses a finite task horizon. Goal/dead end terminate; an otherwise active
episode exhausting its budget truncates. Both end the task return, so the
existing no-bootstrap condition `terminated or truncated` is retained.
Reward values/precedence, Q-key, action catalog, goal modes, RNG behavior and
artifact schemas are unchanged. The detailed contract is
[T1_TIME_STATE_CONTRACT.md](T1_TIME_STATE_CONTRACT.md).

The reproduced bug was the missing pre-transition dead-end guard. Previously,
after a dead-end termination or reset into a dead end, another `step` or pure
`transition` could accept an invalid action and generate another reward/history
entry. Goal and horizon were guarded, but action exhaustion was not.

The minimal runtime fix checks for an empty legal-action list and raises the
same completed-episode ValueError before mutation. That action list is reused
for validation. No mutable done latch is added: pure transitions still replay
earlier nonterminal states independently of the live environment's completion.
Reset recovery and rejection without side effects are tested.

## Test-first evidence

All 26 new tests in `tests/test_t1_time_state_contract.py` were written before
the runtime fix. The initial run produced **3 failed, 23 passed**:

1. `step` after dead-end termination did not raise.
2. Pure `transition` after dead-end termination did not raise.
3. `step` after reset into an initial dead end did not raise.

The other tests, including nonzero-successor Q checks, already passed before
the fix. Thus T1 does not relabel the existing finite-horizon Q-update as a bug
or modify it merely to make a new expected value pass.

After the fix, the new tests plus existing BFS/goal/RL metrics tests produced
**47 passed, 0 failed**. Full regression subsequently produced
**158 passed, 0 failed**, including all four canonical golden baseline tests.

New coverage includes alpha=1 and alpha=.25 Q-updates with nonzero successor
entries; continuation target 17 versus finite-horizon cutoff target -1; terminal
goal/dead end; boundary precedence; initial goal/dead-end return compatibility;
invalid action budget consumption; pure replay; production trainer validity;
control-set/time invariants with alternate valid histories and nested membership;
same-horizon BFS/train/greedy results; and undiscounted recorded versus discounted
training return. The fixtures are in-memory, not new dataset files.

## Exact checks and results

Evidence directory:

```text
outputs/T1/20261015_a829ca95/
```

Each JSON log retains the actual command, exit code, stdout and stderr.

| Check | Result | Evidence |
|---|---|---|
| New contract tests before fix | 3 failed, 23 passed, pytest exit 1 | red_tests.json |
| New + existing RL core tests after fix | 47 passed, exit 0 | green_core_tests.json |
| Full Python suite | 158 passed, 0 failed, 38.94s, exit 0 | python_regression.json |
| Frontend typecheck | PASS, exit 0 | frontend_regression.json |
| Frontend lint | PASS, exit 0 | frontend_regression.json |
| Frontend tests | 31 passed, 0 failed, exit 0 | frontend_regression.json |
| Frontend production build | PASS, exit 0 | frontend_regression.json |

Full Python command actually run:

```text
python -m pytest -q --basetemp C:\Users\NGUYEN~1\AppData\Local\Temp\rladpath_t1_regression_1f_8m63m
```

`pytest.ini` still has its pre-existing fixed `.pytest_tmp` setting. CLI uses a
new unique temporary directory to avoid pytest clearing the old test directory.
No pytest configuration change or cache deletion is part of T1.

Frontend commands, from frontend/:

```text
npm.cmd run typecheck
npm.cmd run lint
npm.cmd run test
npm.cmd run build
```

These are regression checks on existing dependencies, not a fresh npm ci or
security audit. No dependency/lockfile was changed or installed. Existing tests
can generate new output directories and update explicit latest quality reports;
no historical run directory or release ZIP was deleted. Build generates dist
and compiler cache as usual; no frontend source or private export was modified.

## Files changed

| File | Reason |
|---|---|
| src/rladpath/env/attack_path_env.py | Missing action-exhaustion guard; document finite-horizon/state assumptions |
| src/rladpath/agents/qlearning.py | Comment explaining existing no-bootstrap condition; no algorithm change |
| tests/test_t1_time_state_contract.py | New 26-case contract and regression suite |
| docs/T1_TIME_STATE_CONTRACT.md | Explicit approved horizon/state/return semantics and limits |
| docs/T1_WALKTHROUGH.md | This red/green verification and scope report |
| docs/JSON_TO_ATTACK_GRAPH.md | Replace ambiguous external-budget wording with finite task horizon |
| README.md | Link contract and describe completion rejection |

No existing test or golden expectation was edited.

## Integrity and compatibility

Before/after checksum ledgers cover **299 existing files**. Exactly the four
existing files declared above changed: environment, Q-learning comments,
README and graph-pipeline documentation. New tests and documents are additional
files. **238 protected existing files** covering datasets/raw/root-json,
configs, frontend, Action Model and golden specification remained unchanged.
See checksums_before.json, checksums_after.json and integrity.json.

SHA-256 of `docs/BASELINE_BEFORE_REFACTOR.json`, before and after:

```text
572cb882acaf75584721e2a410da320694140a146ea57214ed21f829b2597a19
```

The four golden tests independently reran ASREP, Kerberoast, Local Admin and
ToyGraph seed 42, checking BFS/learned-path canonical hashes and exact Q-table
entries. All passed without updating the specification. No new keys were added
to bfs_result, learned_path or Q-table entries. A1/KAP source files and configs,
all existing datasets and the official UI export retained their bytes.

## Limits and next gate

Control-set state is sufficient under one fixed entry, graph/catalog/goal/H and
valid-only additive-control actions. Invalid actions break the cardinality/time
invariant; this is explicitly tested and not hidden by adding a new Q-key.
Arbitrary resumed histories, stochastic/no-op actions, variable durations and
cross-horizon policies would require a separate design/migration decision.

Shorter optional evaluation limits describe shortened observations and do not
prove failure within the full trained horizon. T1 does not prove convergence,
policy choice learning, scalability or Q-learning superiority.

The next priority is **T2: controlled branching fixtures and policy-choice
evidence**, including detours, unreachable cases and budget failures. No API,
retry, validator, cost model, Dijkstra, benchmark or remediation task was folded
into T1. Work stops at the completed T1 gate.
