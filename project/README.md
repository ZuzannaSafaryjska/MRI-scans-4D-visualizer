# 4D Brain Tumor MRI Visualizer

Desktop application for 4D MRI brain tumor visualization, lesion delineation, quality adjudication, and perfusion profiling built with **Python + Napari + Supabase (PostgreSQL & Storage)**.

## 1. Environment Setup (Conda)

> **Important for cross-platform teams (macOS / Windows / Linux):**
> Never overwrite `environment.yml` with raw `conda env export > environment.yml` (it adds OS-specific build hashes that break teammates' machines). Always edit `environment.yml` cleanly by hand.

```bash
# Create the environment
conda env create -f environment.yml

# Activate it
conda activate mri-4d-visualizer
```

To update an existing environment after pulling changes to `environment.yml`:
```bash
conda env update -f environment.yml --prune
```

## 2. Configuration

Copy `.env.example` to `.env` and fill in the shared team Supabase credentials (or keep `DATABASE_URL=sqlite:///./local_dev.db` for offline development):

```bash
cp .env.example .env
```

## 3. Running the Application

```bash
mri-visualizer
# or:
python -m mri_visualizer.main
```

## 4. Running Tests

```bash
pytest
```

## 5. Project Layout

- `src/mri_visualizer/ui/` — Napari & Qt dock widgets (login, MPR, cine loop, metadata, delineation, adjudication, perfusion)
- `src/mri_visualizer/io/` — DICOM, NIfTI, NRRD loaders, PHI de-identification, DICOM-SEG serialization
- `src/mri_visualizer/processing/` — Pure NumPy/SciPy algorithms (region growing, contour interpolation, volume, Dice, TIC/TTP/MER)
- `src/mri_visualizer/data/` — SQLAlchemy 2.0 models, authentication & session tracking, batched Audit Trail, Supabase Storage
- `src/mri_visualizer/recovery/` — Periodic crash recovery autosave (RPO < 60s)
- `src/mri_visualizer/reports/` — PDF Clinical Report Sheet generator

## 6. Libraries & Dependencies

All dependencies are defined in `environment.yml` and grouped by their role in the system:

### GUI & 4D Visualization
| Library | Purpose in This Project |
| :--- | :--- |
| **`napari`** | Core GPU-accelerated (VisPy/OpenGL) N-dimensional viewer for 4D MRI `(T, Z, Y, X)` navigation, ≥ 60 FPS slice scrubbing (NFR4), interactive `Labels` voxel painting (FR2), Window/Level (`contrast_limits`), colormaps/LUTs, and keyboard shortcuts (NFR3). |
| **`pyside6`** | Official Qt 6 Python bindings powering Napari's desktop window, dialogs (e.g., Login Dialog), timers (`QTimer` for autosave & audit flushing), and custom dock widgets (MPR, Cine Loop, Metadata, Adjudication). |
| **`qtpy`** | Compatibility abstraction layer over Qt bindings (`PySide6`/`PyQt5`/`PyQt6`) so custom Qt widgets stay portable with Napari. |
| **`pyqtgraph`** | Fast, interactive Qt-native scientific plotting for real-time Time-Intensity Curves (TIC) and perfusion inspection inside dock widgets (UC3). |
| **`matplotlib`** | Publication-quality plotting used to render static Time-Intensity Curve (TIC) figures and cross-section overlays embedded into PDF Clinical Report Sheets (UC3). |

### Scientific Computing & Medical Imaging
| Library | Purpose in This Project |
| :--- | :--- |
| **`numpy`** | Core multidimensional array engine for lossless 12/16-bit MRI volumes (FR3), binary/multi-label Annotation Masks, volumetric integration (FR6), and Dice Similarity Score math (UC3). |
| **`scipy`** | Numerical and image-processing primitives (`scipy.ndimage` distance transforms for Contour Interpolation, connected components, and signal analysis for perfusion kinetics). |
| **`scikit-image`** | High-level segmentation utilities such as flood/Threshold-Based Region Growing (FR2, UC2) and morphological mask operations. |
| **`dask`** | Lazy, chunked array evaluation enabling fast (< 5s) ingestion (NFR2) and out-of-core slicing of large 4D MRI datasets without exhausting RAM. |
| **`zarr`** | Chunked, compressed N-dimensional array storage used with Napari/Dask for progressive multi-resolution spatial pyramids (Octree Spatial Hierarchy, UC1). |
| **`simpleitk`** | Medical image I/O and geometry engine for reconstructing 3D/4D DICOM series into aligned volumes with physical voxel spacing/orientation, plus NIfTI/NRRD support (FR4, FR5). |
| **`pydicom`** | Low-level DICOM (`.dcm`) reader/writer used to inspect standardized DICOM metadata headers (FR4) and strip Protected Health Information (PHI) during De-identification (FR5). |
| **`nibabel`** | Standard neuroimaging library for reading and writing NIfTI (`.nii` / `.nii.gz`) volumes and affine (`qform`/`sform`) matrices (Section 5.3). |
| **`pynrrd`** | Lightweight reader/writer for Nearly Raw Raster Data (`.nrrd`) files and multi-label Annotation Masks (Section 5.4). |
| **`highdicom`** | High-level DICOM standard library for serializing and loading compliant multi-frame **DICOM-SEG** segmentation objects linked to parent study UIDs (Section 5.2, UC2/UC3). |

### Database, Authentication, Storage & Config
| Library | Purpose in This Project |
| :--- | :--- |
| **`sqlalchemy`** | Python ORM (v2.0) mapping `User`, `UserSession`, `Study`, `AnnotationMask`, `Adjudication`, `PerfusionResult`, and `AuditLog` tables to PostgreSQL (Supabase) or local SQLite. |
| **`alembic`** | Database schema migration tool keeping all 8 teammates' shared PostgreSQL schema changes versioned and synchronized. |
| **`psycopg`** | Modern PostgreSQL v3 driver used by SQLAlchemy (`postgresql+psycopg://...`) to connect to Supabase PostgreSQL. |
| **`supabase`** | Official Python client used for uploading and downloading compressed Annotation Masks and generated PDF Clinical Reports to/from the private Supabase Storage bucket. |
| **`python-dotenv`** | Loads environment variables (`DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_KEY`, local paths) from the gitignored `.env` file. |
| **`bcrypt`** | Industry-standard password hashing algorithm used by `AuthService` to securely store and verify user passwords. |

### Reporting
| Library | Purpose in This Project |
| :--- | :--- |
| **`fpdf2`** | Pure-Python PDF generator (no OS-specific C dependencies) for creating read-only **Clinical Report Sheets** combining study metadata, tumor overlay cross-sections, and TIC graphs (UC3). |

### Testing & Code Quality
| Library | Purpose in This Project |
| :--- | :--- |
| **`pytest`** | Test runner for automated unit and integration tests covering authentication, login/logout timestamps, batched audit logging, crash recovery, and medical algorithms. |
| **`ruff`** | Fast Python linter and formatter enforcing consistent code style across the team. |
