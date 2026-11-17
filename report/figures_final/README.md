# report/figures_final: canonical figures of the final report

This folder holds every figure of the final capstone report (`RL_ADPath_Capstone_Report_v3_6_Final.docx` / `.pdf`, submitted separately) and the files needed to rebuild or check them. Nothing here was redrawn or edited: each PNG is byte-identical to the image embedded in the v3.6 DOCX (matched by SHA-256).

- 23 figures: Figures 1–21, where Figure 20 has panels (a), (b) and (c).
- 13 diagrams (9 portrait Draw.io diagrams, the overall logical architecture v4 and its 3 crops) and 10 charts (5 SVG charts and 5 matplotlib charts).
- `FIGURE_INDEX.md`: one row per figure (page in the v3.6 PDF, PNG, editable or vector source, data).
- `FIGURE_MANIFEST.json`: caption, page, type, every file with SHA-256 and original path, data source, generator and the embedding check.

## Structure

```
figures_final/
├── README.md, FIGURE_INDEX.md, FIGURE_MANIFEST.json
├── diagrams/
│   ├── drawio/   editable Draw.io sources (10) and FIGURES_PORTRAIT.json (generator record)
│   ├── svg/      vector exports of the portrait diagrams (9)
│   └── png/      PNGs embedded in the report (13), export.json (export sizes, read by the report build) and crops.json (crop boxes of Figure 20)
└── charts/
    ├── source/   CHARTS_MANIFEST.json (inputs of the SVG charts, pinned by SHA-256)
    ├── scripts/  make_charts.py and export_png.py (Figures 8, 10–13); make_figures.py (Figures 9, 15–17, 21; reference copy)
    ├── csv/      values of the five SVG charts; TECHNIQUE_TABLE.csv (input of Figure 15)
    ├── svg/      vector versions of all 10 charts
    └── png/      PNGs embedded in the report (10)
```

No SVG export exists for the overall architecture v4 (Figure 19); its embedded file is the PNG exported by diagrams.net, and the editable source is `diagrams/drawio/RL_ADPath_Overall_Architecture_v4.drawio`. Figures 20(a)–(c) are pixel crops of that PNG (boxes in `crops.json`).

## Where the files came from

| Former location (workspace) | Now |
|---|---|
| `report/drawio/figures_portrait/*_p.{drawio,svg,png}`, `fig11_physical_architecture.*` | `diagrams/{drawio,svg,png}/` |
| `report/drawio/figures_portrait/FIGURES_PORTRAIT.json`, `export.json` | `diagrams/drawio/`, `diagrams/png/` |
| `report/drawio/RL_ADPath_Overall_Architecture_v4.drawio` / `.drawio.png` | `diagrams/drawio/` / `diagrams/png/` |
| `report/v3_5/crops/` | `diagrams/png/` |
| `report/charts/output/` (PNG, SVG, CSV, CHARTS_MANIFEST.json) | `charts/png/`, `charts/svg/`, `charts/csv/`, `charts/source/` |
| `report/charts/make_charts.py`, `export_png.py` | `charts/scripts/` |
| `report/output_v3/build/figures/{fig5_2,fig5_5,fig5_6,fig5_8,figB}*.{png,svg}` | `charts/png/`, `charts/svg/` |

Older diagram versions (overall architecture v1–v3, the landscape diagram set, the v3.4 architecture panels, backups), per-build copies of the chart PNGs, page renders, contact sheets and figure-QA files were moved out of the project into a separate diagram archive of the development workspace, each with its SHA-256 checked before the original was removed. They are not part of the source package. The changelogs of earlier report versions still name the former locations; this table maps them.

## Regenerating

The figures do not need to be regenerated to use the project. If a figure is changed later:

- Portrait diagrams: `report/drawio/make_figures_portrait.py` writes the `.drawio` files to `report/drawio/figures_portrait/`; `report/drawio/export_portrait.py` (with `FIG_DIR` set to that folder) exports SVG and PNG. These generator scripts are kept in the development workspace. Copy the results into `diagrams/` and update `FIGURE_MANIFEST.json`.
- SVG charts: run `charts/scripts/make_charts.py` from the project root, then `charts/scripts/export_png.py <playwright_lib>`; both write to the staging folder `report/charts/output/`. Copy the results into `charts/`.
- Matplotlib charts: `charts/scripts/make_figures.py` is a reference copy of `report/output_v3/build/make_figures.py`, which writes to its own `figures/` folder.

Cleaning up the figures did not change the report, its numbers, the source code, the dataset or any research result.
