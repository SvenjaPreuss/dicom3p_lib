# 🩻 RemoveNoise

![Python](https://img.shields.io/badge/Python-3.9%2B-3776AB?logo=python&logoColor=white)
![DICOM](https://img.shields.io/badge/Format-DICOM-009688)
![CT Preprocessing](https://img.shields.io/badge/Domain-CT%20Preprocessing-5C6BC0)

Automated CT DICOM preprocessing for removing undesired background structures and external artifacts (such as scanner tables, fixation devices, or stray noise) while preserving anatomical consistency across slices.

---

## 🌟 Highlights

- **Spatial slice ordering** — Automatically validates DICOM files and sorts slices along the patient normal vector using `ImagePositionPatient` and `ImageOrientationPatient`.
- **Flexible HU-space segmentation** — Supports adaptive **Otsu thresholding** (with built-in range and inter-slice jump plausibility checks) as well as fixed **Hounsfield Unit (HU)** windows.
- **Inter-slice consistency** — Selects the primary anatomical component via overlap checks against adjacent slices and recovers consistent disconnected structures.
- **Bidirectional mask refinement** — Performs a forward and optional reverse pass (`--backwards-pass`) combined with morphological hole filling and dilation for smooth, reliable masks.
- **Batch-ready CLI & visual QA** — Recursively discovers DICOM series folders, displays progress bars, preserves DICOM metadata, and optionally exports side-by-side PNG visualizations (`--display`).

---

## ℹ️ Overview

Raw CT scans frequently contain non-anatomical structures outside the patient (e.g., headrests, fixation bands, cushions, or scanner tables) that can degrade downstream 3D reconstruction or machine learning pipelines. **RemoveNoise** segments the foreground anatomy slice by slice in Hounsfield Units and masks out all pixels outside the retained region using each slice's minimum intensity value.

Unlike purely 2D slice-independent thresholding, RemoveNoise leverages **spatial continuity across the volume**:
1. Adjacent slices are checked to prevent abrupt Otsu threshold jumps and to ensure the selected largest component overlaps with the previous slice.
2. Small, disconnected anatomical regions that consistently overlap with neighboring slices within a configurable HU range can be re-included.
3. A two-pass (forward + backward) refinement propagates mask information in both directions along the scan axis.

### Module Structure

| File | Description |
| :--- | :--- |
| `cli.py` | Command-line interface for recursive batch processing of DICOM folders |
| `removenoise.py` | Core `NoiseRemover` class implementing sorting, thresholding, refinement, and export |
| `settings.py` | `RemoverSettings` configuration container and `ThresholdMethod` enum |
| `requirements.txt` | Pinned Python package dependencies |

---

## 🚀 Usage

Run the CLI from inside the `Removenoise` directory.

### Quick Start

```bash
python cli.py --input_folder /path/to/raw_dicoms --output_folder /path/to/cleaned_dicoms
```

### Common Examples

**Custom filename pattern + side-by-side QA plots:**
```bash
python cli.py \
  --input_folder ./data/raw \
  --output_folder ./data/cleaned \
  --dicom-re "CT.*" \
  --display
```

**Fixed HU window instead of Otsu thresholding:**
```bash
python cli.py \
  --input_folder ./data/raw \
  --output_folder ./data/cleaned \
  --threshold-method hu \
  --min-hu-value -500 \
  --max-hu-value 3000
```

**Low-memory single-pass mode (disables in-memory reverse pass):**
```bash
python cli.py \
  --input_folder ./data/raw \
  --output_folder ./data/cleaned \
  --no-backwards-pass
```

### CLI Options Reference

<details>
<summary><strong>Click to expand all command-line arguments</strong></summary>

| Argument | Type / Choices | Default | Description |
| :--- | :--- | :--- | :--- |
| `--input_folder` | `Path` *(required)* | — | Root directory searched recursively for DICOM folders matching `--dicom-re`. |
| `--output_folder` | `Path` *(required)* | — | Root directory where `<folder_name>_cleaned` output folders are created. |
| `--dicom-re` | `str` | `"*.dcm"` | Glob pattern used to locate DICOM files (e.g., `"*.dcm"`, `"CT.*"`). |
| `--threshold-method` | `otsu` \| `hu` | `otsu` | Segmentation thresholding method. |
| `--min-hu-value` | `int` | `-1024` | Inclusive lower HU bound (only used with `--threshold-method hu`). |
| `--max-hu-value` | `int` | `3000` | Inclusive upper HU bound (only used with `--threshold-method hu`). |
| `--[no-]threshold-plausability-check` | flag | enabled | Guard against out-of-range Otsu thresholds (`[-1024, 3072]` HU) and slice-to-slice jumps `> 200` HU. |
| `--[no-]component-plausability-check` | flag | enabled | Require the selected largest component to overlap with the previous slice's mask. |
| `--plausability-overlap` | `float` `[0, 1]` | `0.10` | Minimum overlap ratio for primary component plausibility. |
| `--[no-]additional-component-selection` | flag | enabled | Include additional disconnected components that strongly overlap with the neighboring slice. |
| `--additional-component-overlap` | `float` `[0, 1]` | `0.80` | Minimum overlap ratio required to retain an additional component. |
| `--additional-component-min-hu` | `int` | `-1024` | Lower HU bound for overlap counting of additional components. |
| `--additional-component-max-hu` | `int` | `3000` | Upper HU bound for overlap counting of additional components. |
| `--dilation` | `ROWS COLUMNS` | `3 3` | Footprint dimensions `(rows, cols)` for morphological binary dilation. |
| `--[no-]backwards-pass` | flag | enabled | Refine masks in a second reverse pass using the subsequent slice's mask (keeps slice data in memory). |
| `--[no-]display` | flag | disabled | Save side-by-side PNG visualizations (`Input Image`, `Segmentation Mask`, `Processed Image`) in a `graphics/` subfolder. |

</details>

### Output Structure

For every discovered DICOM series folder under `--input_folder`, a matching `<series_name>_cleaned` directory is created inside `--output_folder`:

```text
output_folder/
└── <series_folder_name>_cleaned/
    ├── slice_001.dcm
    ├── slice_002.dcm
    ├── ...
    └── graphics/              # Only created when --display is enabled
        ├── image_0.png
        ├── image_1.png
        └── ...
```

---

## ⬇️ Installation

Requires **Python 3.9+** (tested with Python 3.10).

```bash
# 1. Navigate into the dicom3p_lib directory
cd dicom3p_lib

# 2. (Recommended) Create and activate a virtual environment
python -m venv .venv
# Windows (PowerShell):
.venv\Scripts\Activate.ps1
# Linux / macOS:
source .venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt
```

---

## 🙏 Author & Acknowledgments

- **Author:** Svenja Preuss
- **Acknowledgments:** Development was initially based on the CT preprocessing pipeline by Martin Lo ([`MartinLLo/preprocessing_pipeline`](https://github.com/MartinLLo/preprocessing_pipeline)).
