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
