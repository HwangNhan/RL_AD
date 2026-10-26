# Test results after

Final rerun: `python -m pytest -q --basetemp=outputs/tfinal1`, exit **0**, **209 passed in 35.51s**. Evidence: `outputs/refactor_phase01/python_final.json`.

The first after-run below had 208 passed and one failure because a test copy under a new root-level temporary folder was discovered as another KAP source. Its artifacts were preserved under outputs/refactor_phase01/after/test_workdir_preserved. Using a short basetemp under outputs fixes test isolation without changing production discovery. The recorded first-run failure is retained below.

Commands and complete logs: `outputs/refactor_phase01/after/checks.json`.

## python_tests — exit 1

```text
C:\Users\NguyenNhan\AppData\Local\Programs\Python\Python314\python.exe -m pytest -q --basetemp=C:\Users\NguyenNhan\Desktop\A1\.rf_59b841
            for p in folder.rglob('*') if p.is_file()}
        result=subprocess.run([sys.executable,str(ROOT/'scripts/import_kap_dataset.py'),'--source',str(SOURCE),'--verify-only'],capture_output=True,text=True)
>       assert result.returncode==0,result.stderr
E       AssertionError: ERROR: Source inventory differs from recorded before inventory: {'.rf_59b841/test_duplicate_source_copies_a0/KAP-demo-01-Collect-20261008-060320-036f9292': {'added': ['Collections/KAP-demo-01-20261008-060323-31cd2ea2/Collection.json', 'Collections/KAP-demo-01-20261008-060323-31cd2ea2/KAP-demo-01_20261008060324_BloodHound.zip', 'Collections/KAP-demo-01-20261008-060323-31cd2ea2/KAP-demo-01_20261008060324_compstatus.csv', 'Collections/KAP-demo-01-20261008-060323-31cd2ea2/ZWM2OGU3YmUtNTdlMi00ZDg1LTgyMzktMjVlYTJjZWQ5OTg4.bin', 'Collections/KAP-demo-01-20261008-060323-31cd2ea2/collector-console.txt', 'Collections/KAP-demo-01-20261008-060323-31cd2ea2/collector-help.txt', 'Connectivity.csv', 'Run.json', 'Transcript.txt'], 'removed': [], 'changed': []}}
E         
E       assert 1 == 0
E        +  where 1 = CompletedProcess(args=['C:\\Users\\NguyenNhan\\AppData\\Local\\Programs\\Python\\Python314\\python.exe', 'C:\\Users\\N...323-31cd2ea2/collector-help.txt', 'Connectivity.csv', 'Run.json', 'Transcript.txt'], 'removed': [], 'changed': []}}\n").returncode

tests\test_kap_dataset.py:204: AssertionError
=========================== short test summary info ===========================
FAILED tests/test_kap_dataset.py::test_cli_verify_only_changes_no_normalized_or_audit_files
1 failed, 208 passed in 30.61s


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
   Start at  18:37:37
   Duration  1.71s (environment 50%, tests 23%, setup 12%, transform 10%, import 5%)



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

✓ built in 365ms


```

## toy — exit 0

```text
C:\Users\NguyenNhan\AppData\Local\Programs\Python\Python314\python.exe run_pipeline.py all --dataset-config configs/datasets/toy.yaml --scenario-file configs/scenarios/toy.yaml --seed 42 --episodes 100 --max-steps 20 --output-dir C:\Users\NguyenNhan\Desktop\A1\outputs\refactor_phase01\after\pipelines\toy
Validation passed.
Graph: 7 nodes, 5 edges, 3 actions
BFS reachable: True; action length: 2
Training Q-learning: seed=42, episodes=100, R1
Learned path: success=True, length=2, optimal_against_bfs=True
Artifacts: C:\Users\NguyenNhan\Desktop\A1\outputs\refactor_phase01\after\pipelines\toy\TOYGRAPH\TOY-01\seed_42\20261016T113742708211Z_6db43696


```

## kap — exit 0

```text
C:\Users\NguyenNhan\AppData\Local\Programs\Python\Python314\python.exe run_pipeline.py all --dataset-config configs/datasets/a1_kap.yaml --scenario-file configs/scenarios/kap_combined_win02.yaml --seed 42 --episodes 100 --max-steps 20 --output-dir C:\Users\NguyenNhan\Desktop\A1\outputs\refactor_phase01\after\pipelines\kap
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
Artifacts: C:\Users\NguyenNhan\Desktop\A1\outputs\refactor_phase01\after\pipelines\kap\A1_KAP_DEMO_01\KAP-COMBINED-WIN02\seed_42\20261016T113743083610Z_57e27daf


```

## e1 — exit 0

```text
C:\Users\NguyenNhan\AppData\Local\Programs\Python\Python314\python.exe run_pipeline.py all --dataset-config configs/datasets/a1_enterprise.yaml --scenario-file configs/scenarios/enterprise_session_path.yaml --seed 42 --episodes 100 --max-steps 20 --output-dir C:\Users\NguyenNhan\Desktop\A1\outputs\refactor_phase01\after\pipelines\e1
Validation passed.
WARNING: biased_collection: B0 versus V3 comparison is limited
Graph: 339 nodes, 1049 edges, 739 actions
BFS reachable: True; action length: 3
Training Q-learning: seed=42, episodes=100, R1
Learned path: success=True, length=3, optimal_against_bfs=True
Artifacts: C:\Users\NguyenNhan\Desktop\A1\outputs\refactor_phase01\after\pipelines\e1\E1_ENTERPRISE_MAIN\ENTERPRISE-SESSION-PATH-01\seed_42\20261016T113743516819Z_fe80f0f5


```

