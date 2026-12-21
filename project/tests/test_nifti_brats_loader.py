"""Unit tests for NIfTI (.nii.gz) lossless loading and BraTS dataset.json parsing."""

from __future__ import annotations

import json
from pathlib import Path

import nibabel as nib
import numpy as np

from mri_visualizer.io.loaders import load_brats_dataset_json, load_nifti


def test_load_nifti_4d_preserves_lossless_int16_and_reorders_axes(tmp_path: Path) -> None:
    # Original NIfTI shape: (X=10, Y=12, Z=6, T=4)
    raw = np.arange(10 * 12 * 6 * 4, dtype=np.int16).reshape((10, 12, 6, 4))
    affine = np.diag([1.0, 1.5, 2.0, 1.0])
    img_path = tmp_path / "BRATS_001.nii.gz"
    nib.save(nib.Nifti1Image(raw, affine), str(img_path))

    vol = load_nifti(img_path, channel_names=["FLAIR", "T1w", "T1gd", "T2w"])

    assert vol.name == "BRATS_001"
    assert vol.raw_shape_xyzt == [10, 12, 6, 4]
    # Transposed for Napari: (T=4, Z=6, Y=12, X=10)
    assert vol.data.shape == (4, 6, 12, 10)
    assert vol.data.dtype == np.int16
    assert vol.bit_depth == 16
    assert vol.voxel_spacing_mm == [1.0, 1.5, 2.0]
    assert vol.napari_scale_zyx == (2.0, 1.5, 1.0)
    assert vol.channel_names == ["FLAIR", "T1w", "T1gd", "T2w"]


def test_load_brats_dataset_json(tmp_path: Path) -> None:
    (tmp_path / "imagesTr").mkdir()
    (tmp_path / "labelsTr").mkdir()
    (tmp_path / "imagesTs").mkdir()

    img_tr = tmp_path / "imagesTr" / "BRATS_001.nii.gz"
    lbl_tr = tmp_path / "labelsTr" / "BRATS_001.nii.gz"
    img_ts = tmp_path / "imagesTs" / "BRATS_485.nii.gz"
    for p in (img_tr, lbl_tr, img_ts):
        p.write_bytes(b"")

    manifest = {
        "name": "BRATS",
        "description": "Gliomas segmentation tumour and oedema in on brain images",
        "modality": {"0": "FLAIR", "1": "T1w", "2": "t1gd", "3": "T2w"},
        "labels": {"0": "background", "1": "edema", "2": "non-enhancing tumor", "3": "enhancing tumour"},
        "training": [{"image": "./imagesTr/BRATS_001.nii.gz", "label": "./labelsTr/BRATS_001.nii.gz"}],
        "test": ["./imagesTs/BRATS_485.nii.gz"],
    }
    json_path = tmp_path / "dataset.json"
    json_path.write_text(json.dumps(manifest), encoding="utf-8")

    ds = load_brats_dataset_json(json_path)
    assert ds.name == "BRATS"
    assert len(ds.cases) == 2
    assert ds.cases[0].case_id == "BRATS_001"
    assert ds.cases[0].split == "training"
    assert ds.cases[0].image_path == img_tr.resolve()
    assert ds.cases[0].label_path == lbl_tr.resolve()
    assert ds.cases[1].case_id == "BRATS_485"
    assert ds.cases[1].split == "test"
    assert ds.cases[1].label_path is None
