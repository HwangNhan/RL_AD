# API Requirements

This historical endpoint sketch is superseded by the authoritative
[`docs/API_CONTRACT.md`](../docs/API_CONTRACT.md) and
[`docs/EXPERIMENT_SCHEMA.md`](../docs/EXPERIMENT_SCHEMA.md).
No API is implemented. The descriptions below are retained as historical design;
do not use their old payload names or endpoint shapes for implementation.

## Dataset Management
`GET /api/datasets`
- Returns list of available datasets (id, name, type, validation status).

`GET /api/datasets/{id}`
- Returns detailed metadata for a specific dataset, including node/edge counts, limitations, and provenance.

## Graph Visualization
`GET /api/datasets/{id}/graph`
- Returns graph data tailored for Cytoscape.js.
- Requires pagination or level-of-detail bounding for large graphs.

`GET /api/datasets/{id}/nodes`
- Search and pagination for nodes.

`GET /api/datasets/{id}/sources`
- List viable attack starting points (e.g. compromised users).

`GET /api/datasets/{id}/targets`
- List high-value targets (e.g. Domain Admins, DC computers).

## Path Analysis
`POST /api/path-analysis`
- Request payload: `{ datasetId, source, target, algorithm (BFS|Dijkstra) }`
- Response: Returns calculated attack path, hop count, and modeled costs.

## RL Training & Execution
`POST /api/training`
- Request payload: `{ datasetId, source, target, episodes, alpha, gamma, epsilon... }`
- Response: `{ run_id }`
- Triggers background Q-learning task.

`GET /api/training/{run_id}`
- Returns status of the training job (Idle, Running, Completed, Failed).

`GET /api/training/{run_id}/metrics`
- Returns rolling metrics (reward, success rate, length) for charts.

## Choke Point & Remediation (Planned)
`GET /api/datasets/{id}/chokepoints`
- Returns statistically significant choke points based on paths.

`POST /api/remediation/simulate`
- Submits an edge removal to simulate security improvements.
- Returns Before/After comparison metrics.
