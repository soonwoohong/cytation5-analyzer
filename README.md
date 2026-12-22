# Cytation5 Analyzer

A browser application for Cytation5 kinetic curves, QuantStudio qPCR
amplification curves, and target-by-crRNA heatmaps on 96- and 384-well plates.

[Open the GitHub Pages application](https://soonwoohong.github.io/cytation5-analyzer/)

Raw files are processed locally in the browser. The application does not
upload or store experimental data.

## Analysis Workflow

- Import a raw Cytation5 `.xlsx`, `.xlsm`, `.csv`, `.tsv`, or `.txt` export.
  Gen5 kinetic CSVs can be tab-delimited and omit well names. For a
  single read channel, keep the instrument metadata, time, temperature and
  all 96 or 384 well positions, including empty fields. The analyzer reads
  positions in plate order (A1 across row A, then B1 across row B).
  For multiple channels, include the channel and well headers.
- For QuantStudio, import the **Amplification Data** CSV. The analyzer reads
  the well address from **Well Position** and the x-axis from **Cycle Number**.
  In exports that identify dyes under **Target**, that field supplies the
  channel. The plate map supplies the experimental target and crRNA labels.
  Rows marked **Omit** are excluded.
- Use **Channel** to switch between reads. For qPCR, choose **Rn** or **dRn**
  under **Signal**. The analyzer uses the instrument's exported values and
  defaults to Rn when available. Optional per-well baseline subtraction
  subtracts the first available value of the selected signal.
- Optionally import a grid-style or flat plate map.
- Plot every detected well by its plate address when no map is supplied.
- Edit well, target, crRNA, replicate, and inclusion fields in the plate-map
  table or paste a CSV/TSV table directly into the application.
- Plot replicate-mean kinetic curves in crRNA facets with an SD band, SD error
  bars, or no error display.
- Apply per-well baseline subtraction and customize line width, line style,
  panel count, legend placement, axes, typography, and publication palettes.
- Click **Auto** beside **Y maximum** to restore automatic scaling. Under
  **Figure → Label order**, move targets or crRNAs up and down to set the
  order in figures and CSVs. **Reset** restores plate-map order.
- In **Kinetic curves → Figure → NTC target**, choose a target to style as
  the no-template control across all panels, or choose **No NTC** to turn
  off control styling. **Auto** detects labels such as `NTC` and `NTC2`.
  The NTC color defaults to black and the Auto line style uses dashes.
  Figure settings save this choice. Each new analysis starts on Auto.
- Generate mean-signal heatmaps at any sampled time or cycle with ten palettes,
  reversible scales, optional annotations, and manual color limits.
- Inspect mappings as editable tables or visual 96/384-well plate layouts.
- Export 16:9 figures as PNG or SVG, save any crRNA panel as a standalone
  figure with its own axes and legend, and download analysis tables as CSV or
  reusable figure settings as JSON.

## Python Architecture

The analysis engine is a standard Python package under
`src/cytation5_analyzer/`. It owns Cytation parsing, duplicate-sheet
detection, optional mapping, replicate aggregation, baseline subtraction,
kinetic summaries, and heatmap matrices.

The GitHub Pages interface loads that same package with Pyodide and renders
the returned analysis with Plotly.js. JavaScript is limited to browser file
handling, controls, the editable mapping table, and interactive rendering.

The XLSX reader uses Python's standard ZIP and XML libraries, so the package
has no runtime dependencies.

## Plate Maps

A plate map may be:

- A 96/384-well grid containing a `96 maps` or `384 maps` marker and cells
  with `target:` and `crRNA:` entries.
- A flat table with `well`, `target` (or `condition`), and `crRNA` (or
  `assay`) columns. `replicate` and `include` columns are optional.

When no plate map is supplied, each raw well is included with:

```text
target = well address
crRNA = Plate wells
replicate = 1
```

## Python Package

Install the package in editable mode:

```bash
python -m pip install -e .
```

Inspect a Cytation export:

```bash
cytation5-analyzer raw_data.xlsx --mapping plate_map.csv
```

## Local Web Development

Build and serve the same static artifact used by GitHub Pages:

```bash
python scripts/build_site.py
python -m http.server 8000 --directory _site
```

Open `http://localhost:8000/`.

The first visit loads the bundled Pyodide runtime and pinned Plotly runtime;
later visits use the browser cache.

## Tests

```bash
PYTHONPATH=src python -m unittest discover -s tests -p "test_*.py" -v
```

Tests cover optional and imported maps, replicate aggregation, baseline
subtraction, pasted map tables, XLSX parsing, and the GitHub Pages artifact.
The parser is also validated locally against the supplied Cytation5 datasets
without adding those experimental files to the repository.

## License

The application is MIT licensed. The bundled Pyodide runtime is distributed
under the Mozilla Public License 2.0; its license is included at
`web/vendor/pyodide/LICENSE`.
