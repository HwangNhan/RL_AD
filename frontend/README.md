# RL-ADPath Frontend

This is the official React artifact viewer for RL-ADPath A1. It displays saved
Python graph, Dijkstra and tabular Q-learning results. Choke points and remediation are planned.

## Architecture
The typed `ArtifactDataProvider` validates schema version 2, then maps raw JSON
to domain models. A future API provider must keep exact dataset/source/target/
algorithm matching and shared goal semantics. FastAPI is not implemented.

- `src/components`: Reusable UI elements and feature-specific components.
- `src/pages`: Top-level route components.
- `src/services`: Data provider interfaces and implementations.
- `src/types`: TypeScript definitions mirroring the Python data models.

## Development

Verified with Node 24.21.0 and npm 11.19.0. Vite 8 requires a compatible modern
Node release. Tailwind 4 requires modern browsers; see the
[official upgrade guide](https://tailwindcss.com/docs/upgrade-guide).

```bash
python scripts/export_ui_results.py
cd frontend
npm ci
npm run dev
```

To run type checking and build:
```bash
npm run typecheck
npm run lint
npm run test
npm run build
```

## Phase 1 Implementation Status
- **App Shell**: Completed (Sidebar, Topbar).
- **Overview**: Completed.
- **Data Sources**: Completed.
- **Attack Graph**: Completed (Using Cytoscape.js).
- **Attack Path Analysis**: Completed.
- **Planned Features**: Placeholder routes created for RL Training, Choke Points, Remediation, Benchmark, Reports.
- **Backend API**: Currently missing. Application uses static exported data from `public/data/a1_results.json`.

Runtime/build verification and headless browser checks are recorded in
`../docs/STABILIZATION_REPORT.md`. Use `npm run test:watch` for local test work.
The local export contains lab data and is ignored by Git; use the synthetic
`public-demo` package for a public demo. No live AD connection or dynamic execution
is present. B0 is valid without a path; ToyGraph appears only once.

KAP is exported as `KAP · Combined Demo`, with stage A1, experimental quality,
limited comparison, source/target IDs, real Dijkstra/learned paths and saved training metrics.
Its provenance detail preserves collector/host availability and collection failures.
`A1 Experimental – Not A3` is explicit. Public packages continue to include only ToyGraph.
