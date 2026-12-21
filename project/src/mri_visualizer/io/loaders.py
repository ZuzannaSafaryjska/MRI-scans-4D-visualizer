"""Medical image loaders for NIfTI (.nii / .nii.gz) and BraTS dataset.json."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import nibabel as nib
import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class LoadedVolume:
    """In-memory volumetric MRI or label mask ready for Napari visualization."""

    name: str
    path: Path
    data: np.ndarray  # Ordered (Z, Y, X) for 3D or (T, Z, Y, X) for 4D
    raw_shape_xyzt: list[int]  # Original NIfTI (X, Y, Z[, T]) shape
    voxel_spacing_mm: list[float]  # [dx, dy, dz] in millimeters
    napari_scale_zyx: tuple[float, float, float]  # (dz, dy, dx) for Napari layer scale
    bit_depth: int
    dtype_name: str
    source_format: str = "nifti"
    channel_names: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class BraTSCase:
    """Single patient case parsed from BraTS / MSD dataset.json."""

    case_id: str
    split: str  # "training" or "test"
    image_path: Path
    label_path: Path | None = None


@dataclass
class BraTSDataset:
    """Parsed BraTS / Medical Segmentation Decathlon dataset.json descriptor."""

    name: str
    description: str
    root_dir: Path
    modalities: dict[str, str]
    labels: dict[str, str]
    cases: list[BraTSCase]


def _extract_bit_depth(dtype: np.dtype) -> int:
    return int(dtype.itemsize * 8)


def load_nifti(path: Path, channel_names: list[str] | None = None) -> LoadedVolume:
    """Load a 3D or 4D NIfTI (.nii / .nii.gz) preserving raw pixel fidelity (FR3).

    NIfTI stores axes as (X, Y, Z) or (X, Y, Z, T/C).
    For Napari axial-first navigation, we transpose to (Z, Y, X) or (T/C, Z, Y, X).
    """
    path = Path(path)
    img = nib.load(str(path))

    # Preserve raw on-disk dtype without forced float64 upcasting or lossy truncation (FR3)
    raw_data = np.asanyarray(img.dataobj)
    raw_shape = [int(dim) for dim in raw_data.shape]

    zooms = img.header.get_zooms()
    dx = float(zooms[0]) if len(zooms) > 0 else 1.0
    dy = float(zooms[1]) if len(zooms) > 1 else 1.0
    dz = float(zooms[2]) if len(zooms) > 2 else 1.0

    if raw_data.ndim == 3:
        # (X, Y, Z) -> (Z, Y, X)
        napari_data = np.transpose(raw_data, (2, 1, 0))
    elif raw_data.ndim == 4:
        # (X, Y, Z, T) -> (T, Z, Y, X)
        napari_data = np.transpose(raw_data, (3, 2, 1, 0))
    else:
        raise ValueError(f"Unsupported NIfTI dimensionality: {raw_data.ndim}D (expected 3D or 4D)")

    header_info: dict[str, Any] = {
        "file_name": path.name,
        "raw_shape_xyzt": raw_shape,
        "napari_shape": [int(d) for d in napari_data.shape],
        "voxel_spacing_mm": [dx, dy, dz],
        "dtype": str(raw_data.dtype),
        "sform_code": int(img.header["sform_code"]),
        "qform_code": int(img.header["qform_code"]),
        "xyzt_units": img.header.get_xyzt_units(),
    }
    if len(zooms) > 3:
        header_info["temporal_spacing"] = float(zooms[3])

    case_name = path.name.removesuffix(".gz").removesuffix(".nii")
    resolved_channels = channel_names or (
        [f"Channel {i}" for i in range(napari_data.shape[0])] if napari_data.ndim == 4 else []
    )

    logger.info(
        "Loaded NIfTI '%s' shape=%s dtype=%s spacing_mm=%s",
        path.name,
        raw_shape,
        raw_data.dtype,
        [dx, dy, dz],
    )

    return LoadedVolume(
        name=case_name,
        path=path,
        data=napari_data,
        raw_shape_xyzt=raw_shape,
        voxel_spacing_mm=[dx, dy, dz],
        napari_scale_zyx=(dz, dy, dx),
        bit_depth=_extract_bit_depth(raw_data.dtype),
        dtype_name=str(raw_data.dtype),
        source_format="nifti",
        channel_names=resolved_channels,
        metadata=header_info,
    )


def load_brats_dataset_json(dataset_json_path: Path) -> BraTSDataset:
    """Parse a BraTS / Medical Segmentation Decathlon dataset.json manifest."""
    dataset_json_path = Path(dataset_json_path)
    root_dir = dataset_json_path.parent
    raw = json.loads(dataset_json_path.read_text(encoding="utf-8"))

    modalities = {str(k): str(v) for k, v in raw.get("modality", {}).items()}
    labels = {str(k): str(v) for k, v in raw.get("labels", {}).items()}

    cases: list[BraTSCase] = []

    for entry in raw.get("training", []):
        if isinstance(entry, dict) and "image" in entry:
            img_path = (root_dir / entry["image"]).resolve()
            lbl_path = (root_dir / entry["label"]).resolve() if entry.get("label") else None
            case_id = img_path.name.removesuffix(".gz").removesuffix(".nii")
            cases.append(
                BraTSCase(
                    case_id=case_id,
                    split="training",
                    image_path=img_path,
                    label_path=lbl_path,
                )
            )

    for entry in raw.get("test", []):
        rel_path = entry["image"] if isinstance(entry, dict) else entry
        img_path = (root_dir / rel_path).resolve()
        case_id = img_path.name.removesuffix(".gz").removesuffix(".nii")
        cases.append(
            BraTSCase(
                case_id=case_id,
                split="test",
                image_path=img_path,
                label_path=None,
            )
        )

    logger.info(
        "Parsed BraTS dataset.json '%s': %d cases, modalities=%s",
        raw.get("name", dataset_json_path.name),
        len(cases),
        list(modalities.values()),
    )

    return BraTSDataset(
        name=str(raw.get("name", "BraTS Dataset")),
        description=str(raw.get("description", "")),
        root_dir=root_dir,
        modalities=modalities,
        labels=labels,
        cases=cases,
    )
