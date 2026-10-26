# Dependency security review — 2026-10-09

Initial registry audit reported **11 affected package entries**: 6 high and
5 moderate, no critical. These include transitive effects; they are not 11
independent exploitable vulnerabilities. No `npm audit fix --force` or
`--legacy-peer-deps` was used.

| Package / affected chain | Initial severity | Scope | Project exposure | Resolution | Compatibility work |
|---|---|---|---|---|---|
| react-router / react-router-dom | Moderate | Runtime | Navigation with attacker-supplied paths; SSR hydration advisory less relevant to this client-only viewer | react-router-dom 7.18.4 | Existing declarative routes verified by tests and headless browser |
| vite | High / Moderate | Development | Dev server file access and Windows path handling | Vite 8.3.4 | Modern Node, plugin-react 6.1.2, Rolldown split config; clean build |
| esbuild via old Vite | Moderate | Development | Old development-server request handling | Old Vite chain removed by Vite 8 | Native build dependencies installed by npm ci |
| braces → micromatch / chokidar / fast-glob → tailwindcss | High | Development | Processing pathological source/glob patterns | Legacy chain removed by Tailwind 4.3.3 | New PostCSS plugin and CSS import; no nonexistent braces patch assumed |
| postcss-selector-parser → postcss-nested → tailwindcss | Moderate | Development | Pathological CSS selector processing | Legacy Tailwind chain removed | Tailwind 4 config compatibility and browser check |

Runtime group was upgraded first, then build/test tooling. ESLint was moved from
unsupported version 9 to version 10 with compatible hooks/TypeScript ESLint peers.
Vitest 5 requires compatible Node types; `@types/node` is on version 24 rather than
forcing an incompatible peer dependency. Unused React Cytoscape wrapper, dagre and
Recharts dependencies were removed after checking imports; native Cytoscape/fCoSE
remain. Application type checking is strict, and lint rules are not disabled to
hide errors.

Tailwind 4 requires modern browsers and uses the dedicated PostCSS plugin;
[official migration documentation](https://tailwindcss.com/docs/upgrade-guide).
Vite uses lazy graph routing and separates the fCoSE layout chain using the
[official Rolldown code splitting interface](https://rolldown.rs/reference/OutputOptions.codeSplitting).

Final `npm audit --json` and `npm audit --omit=dev --json` results are stored in
`outputs/stabilization/final_checks.json` with exact command output. Both reported
zero registry-listed vulnerabilities on the final locked dependency tree. This is
an audit of known advisories, not a proof of absence of all vulnerabilities.

The execution environment supplies `NODE_TLS_REJECT_UNAUTHORIZED=0`; npm reported
that ambient setting during registry access. This review did not modify global
settings. Registry results and lockfile integrity were collected as returned;
normal developer/CI installs should use valid certificate verification.
