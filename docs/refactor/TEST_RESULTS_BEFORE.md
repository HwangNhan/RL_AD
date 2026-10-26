# Test results before

Commands and complete logs: `outputs/refactor_phase01/before/checks.json`.

## python_tests — exit 1

```text
C:\Users\NguyenNhan\AppData\Local\Programs\Python\Python314\python.exe -m pytest -q --basetemp=C:\Users\NguyenNhan\Desktop\A1\outputs\refactor_phase01\before\pytest_8808beb95ab44c2a86b04025e6e826e4
enNhan\\Desktop\\A1\\datasets\\A1\\source\\kap_original\\KAP-demo-01-Collect-20261008-060320-036f9292\\Collections\\KAP-demo-01-20261008-060323-31cd2ea2\\KAP-demo-01_20261008060324_compstatus.csv', 'C:\\Users\\NguyenNhan\\Desktop\\A1\\outputs\\refactor_phase01\\before\\pytest_8808beb95ab44c2a86b04025e6e826e4\\test_duplicate_source_copies_a0\\KAP-demo-01-Collect-20261008-060320-036f9292\\Collections\\KAP-demo-01-20261008-060323-31cd2ea2\\KAP-demo-01_20261008060324_compstatus.csv', '[WinError 3] The system cannot find the path specified'), ('C:\\Users\\NguyenNhan\\Desktop\\A1\\datasets\\A1\\source\\kap_original\\KAP-demo-01-Collect-20261008-060320-036f9292\\Collections\\KAP-demo-01-20261008-060323-31cd2ea2\\ZWM2OGU3YmUtNTdlMi00ZDg1LTgyMzktMjVlYTJjZWQ5OTg4.bin', 'C:\\Users\\NguyenNhan\\Desktop\\A1\\outputs\\refactor_phase01\\before\\pytest_8808beb95ab44c2a86b04025e6e826e4\\test_duplicate_source_copies_a0\\KAP-demo-01-Collect-20261008-060320-036f9292\\Collections\\KAP-demo-01-20261008-060323-31cd2ea2\\ZWM2OGU3YmUtNTdlMi00ZDg1LTgyMzktMjVlYTJjZWQ5OTg4.bin', '[WinError 3] The system cannot find the path specified')]

..\..\AppData\Local\Programs\Python\Python314\Lib\shutil.py:608: Error
=========================== short test summary info ===========================
FAILED tests/test_api_research.py::test_actual_job_honors_dataset_scenario_seed_and_hyperparameters
FAILED tests/test_api_research.py::test_actual_risk_job_saves_parameter_fingerprint_and_report
FAILED tests/test_kap_dataset.py::test_duplicate_source_copies_are_retained_and_conflicts_stop
3 failed, 203 passed in 31.75s


```

## typecheck — exit 0

```text
npm.cmd run typecheck

> rl-adpath-frontend@0.1.0 typecheck
> tsc -b



```

## lint — exit 0

```text
npm.cmd run lint

> rl-adpath-frontend@0.1.0 lint
> eslint .



```

## test — exit 0

```text
npm.cmd run test

> rl-adpath-frontend@0.1.0 test
> vitest run


 RUN  v5.0.3 C:/Users/NguyenNhan/Desktop/A1/frontend


 Test Files  8 passed (8)
      Tests  55 passed (55)
   Start at  18:35:15
   Duration  1.78s (environment 49%, tests 24%, setup 12%, transform 10%, import 4%)



```

## build — exit 0

```text
npm.cmd run build

> rl-adpath-frontend@0.1.0 build
> tsc -b && vite build

vite v8.3.4 building client environment for production...
transforming...
✓ 1592 modules transformed.
rendering chunks...
computing gzip size...
dist/index.html                            0.50 kB │ gzip:   0.34 kB
dist/assets/index-DJ6acWTL.css            27.34 kB │ gzip:   6.42 kB
dist/assets/graph-layout-j1pqHdvR.js     122.11 kB │ gzip:  32.84 kB
dist/assets/index-BblhqZqz.js            275.06 kB │ gzip:  86.28 kB
dist/assets/AttackGraphPage-BQaE4yJS.js  449.41 kB │ gzip: 142.65 kB

✓ built in 391ms


```

## toy — exit 0

```text
C:\Users\NguyenNhan\AppData\Local\Programs\Python\Python314\python.exe run_pipeline.py all --dataset-config configs/datasets/toy.yaml --scenario-file configs/scenarios/toy.yaml --seed 42 --episodes 100 --max-steps 20 --output-dir C:\Users\NguyenNhan\Desktop\A1\outputs\refactor_phase01\before\pipelines\toy
Validation passed.
Graph: 7 nodes, 5 edges, 3 actions
BFS reachable: True; action length: 2
Training Q-learning: seed=42, episodes=100, R1
Learned path: success=True, length=2, optimal_against_bfs=True
Artifacts: C:\Users\NguyenNhan\Desktop\A1\outputs\refactor_phase01\before\pipelines\toy\TOYGRAPH\TOY-01\seed_42\20261016T113520854376Z_12965d72


```

## kap — exit 0

```text
C:\Users\NguyenNhan\AppData\Local\Programs\Python\Python314\python.exe run_pipeline.py all --dataset-config configs/datasets/a1_kap.yaml --scenario-file configs/scenarios/kap_combined_win02.yaml --seed 42 --episodes 100 --max-steps 20 --output-dir C:\Users\NguyenNhan\Desktop\A1\outputs\refactor_phase01\before\pipelines\kap
Validation passed.
WARNING: No matched baseline was collected under identical host availability
WARNING: Old B0 cannot support an unrestricted global comparison with KAP
WARNING: Session collection contains access-denied or incomplete results
WARNING: PC01.AD.RLADPATH.COM was unavailable during collection
WARNING: Ubuntu is not a Windows SharpHound collection target
WARNING: Pass-the-Hash was not verified
WARNING: Exploit success was not tested
WARNING: This dataset is not an A3 release
Graph: 316 nodes, 919 edges, 642 actions
BFS reachable: True; action length: 2
Training Q-learning: seed=42, episodes=100, R1
Learned path: success=True, length=2, optimal_against_bfs=True
Artifacts: C:\Users\NguyenNhan\Desktop\A1\outputs\refactor_phase01\before\pipelines\kap\A1_KAP_DEMO_01\KAP-COMBINED-WIN02\seed_42\20261016T113521225903Z_b9ed7053


```

## e1 — exit 0

```text
C:\Users\NguyenNhan\AppData\Local\Programs\Python\Python314\python.exe run_pipeline.py all --dataset-config configs/datasets/a1_enterprise.yaml --scenario-file configs/scenarios/enterprise_session_path.yaml --seed 42 --episodes 100 --max-steps 20 --output-dir C:\Users\NguyenNhan\Desktop\A1\outputs\refactor_phase01\before\pipelines\e1
Validation passed.
WARNING: biased_collection: B0 versus V3 comparison is limited
Graph: 339 nodes, 1049 edges, 739 actions
BFS reachable: True; action length: 3
Training Q-learning: seed=42, episodes=100, R1
Learned path: success=True, length=3, optimal_against_bfs=True
Artifacts: C:\Users\NguyenNhan\Desktop\A1\outputs\refactor_phase01\before\pipelines\e1\E1_ENTERPRISE_MAIN\ENTERPRISE-SESSION-PATH-01\seed_42\20261016T113521636049Z_fb0ed6f9


```

Baseline: 203 passed, 3 failed. API job logs identify WinError 206/3 for overlong nested paths; KAP copy also fails under the long audit basetemp. After-run uses a shorter unique basetemp in repository root. No source data is repaired. The KAP ordering assertion happened to pass on this Windows run; cross-platform comparison is still corrected.
