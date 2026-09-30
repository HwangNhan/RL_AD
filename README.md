# RL-ADPath

Reinforcement Learning for Active Directory Attack Path Discovery.

## Phase 1 — Toy AD Attack Graph

A small, hand-crafted AD attack graph (9 nodes, 9 edges) for verifying the
graph-loading and pathfinding pipeline before moving to ADSynth-generated data.

### Quick start

```bash
# Install dependencies
pip install -r requirements.txt

# Run the pipeline check script
python scripts/check_toy_graph.py

# Run unit tests
pytest tests/test_toy_graph.py -v
```

### Project structure

```text
datasets/toy/toy_ad_graph.json   # Toy AD graph data
src/graph_builder.py             # Graph loader, validator, path utilities
scripts/check_toy_graph.py       # Manual pipeline check script
tests/test_toy_graph.py          # Unit tests (16 tests)
```

### Notes

- The toy graph is **only** for testing graph-loading and pathfinding logic.
  It will be replaced by ADSynth-generated graphs in later phases.
- **`HasSession`** in the toy graph is used as a simplified transition.
  When processing real SharpHound data, you must verify computer control
  (e.g., `AdminTo`, `CanRDP`) before allowing a transition to a user with
  an active session on that computer.

## Phase 2 — Gymnasium Environment

Implements the standard Gymnasium environment `ADPathEnv` over the toy graph.

### Run Random Agent

```bash
python scripts/run_random_agent.py --episodes 100 --seed 42
```

### Run All Tests

```bash
python -m pytest tests/test_ad_attack_env.py -v
python -m pytest -v
```

### Notes
- Phase 2 focuses strictly on testing the environment framework.
- The random agent is not a learning algorithm; it simply picks valid actions randomly.
- Cost and risk metrics are tracked in `info` but are not yet integrated into the rewards.
- Q-learning and advanced rewards will be implemented in Phase 3.

## Phase 4A — Import ADSynth Dataset

Parses and validates the raw ADSynth JSONL graph without reinforcement learning elements.

### Profile the dataset

```bash
.\.venv\Scripts\python.exe scripts/profile_adsynth_graph.py --dataset datasets/adsynth/raw/vul_1k_seed_1.jsonl
```

### Run All Tests

```bash
python -m pytest -v
```

### Notes
- Ensure dataset files are available before profiling.
- Graph loader strictly validates JSONL schema and checks for dangling edges.
- Edge costs and risk are not assigned in this phase.

Phase 4A reads one JSON object per line (including ADSynth exports originally
named `.json`) and preserves every relationship and its direction in a
`networkx.MultiDiGraph`. Node keys and relationship keys are string IDs.
Original properties are available as attributes and in a `properties` dictionary
so metadata name collisions do not discard source values. Blank lines are invalid.
Relationship properties may be omitted, but must be an object when present.

The profile lists all highvalue nodes and enabled users with explicit
`owned=False`, and reports endpoint types and structural reachability to Domain
Admins on the full directed graph. Reachability excludes the target itself;
the zero-length-path count is also shown. This does not establish executable
attack paths. Duplicate IDs or dangling references cause validation to fail
with the source line number. No cost, risk, or detection probability is invented;
ADPathEnv and Q-learning are unchanged and no training is run.

Run the full suite with `.\.venv\Scripts\python.exe -m pytest -v`.

## Phase 4B — Attack-only graph MVP

Builds a separate graph using an explicit policy for relation names **and both
endpoint types**. Only direct edges are retained; structural, conditional,
unsupported and endpoint-mismatch edges are counted separately. The JSON report
includes every endpoint anomaly, Domain Admin targets identified by SID `-512`,
candidate counts, full-versus-filtered reachability, and up to 10 deterministic
BFS paths measured by edge count.

```powershell
.\.venv\Scripts\python.exe scripts/analyze_attack_graph.py --dataset datasets/adsynth/raw/vul_1k_seed_1.jsonl --policy config/attack_relations_v1.json --output reports/phase4b/vul_1k_seed_1_attack_graph_analysis.json
.\.venv\Scripts\python.exe -m pytest -v
```

See [policy rationale and limitations](docs/attack_relation_policy.md) and the
[versioned policy](config/attack_relations_v1.json). This is an MVP based on a
direct-edge policy, not a complete BloodHound simulation or a guarantee that a
path is executable. No cost/risk/detection probability is assigned. Raw data,
ADPathEnv and Q-learning remain unchanged; this analysis does not train an agent.
Generated reports are local artifacts under the existing ignored `reports/`
directory.
