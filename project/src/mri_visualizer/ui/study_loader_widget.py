"""Napari dock widget for UC1 Study Ingestion (BraTS dataset.json & NIfTI) + FR4 Metadata."""

from __future__ import annotations

import logging
import time
from pathlib import Path

import napari
import numpy as np
from qtpy.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)
from sqlalchemy import select

from mri_visualizer.data.audit import AuditTrailService
from mri_visualizer.data.database import Database
from mri_visualizer.data.models import AuditAction, Study, User
from mri_visualizer.io.loaders import (
    BraTSDataset,
    LoadedVolume,
    load_brats_dataset_json,
    load_nifti,
)

logger = logging.getLogger(__name__)


class StudyLoaderWidget(QWidget):
    """Dock widget to load BraTS dataset.json or individual .nii/.nii.gz studies."""

    def __init__(
        self,
        viewer: napari.Viewer,
        db: Database,
        audit_service: AuditTrailService,
        current_user: User,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.viewer = viewer
        self.db = db
        self.audit_service = audit_service
        self.current_user = current_user
        self._dataset: BraTSDataset | None = None

        layout = QVBoxLayout(self)

        # --- BraTS dataset.json loader ---
        brats_group = QGroupBox("BraTS Dataset (dataset.json)")
        brats_layout = QVBoxLayout(brats_group)

        self.open_json_btn = QPushButton("Open dataset.json...")
        self.open_json_btn.clicked.connect(self._on_open_dataset_json)
        brats_layout.addWidget(self.open_json_btn)

        self.dataset_label = QLabel("No dataset.json loaded")
        self.dataset_label.setWordWrap(True)
        brats_layout.addWidget(self.dataset_label)

        self.case_combo = QComboBox()
        self.case_combo.setEnabled(False)
        brats_layout.addWidget(self.case_combo)

        self.load_mask_cb = QCheckBox("Load ground-truth mask (if available)")
        self.load_mask_cb.setChecked(True)
        brats_layout.addWidget(self.load_mask_cb)

        self.split_channels_cb = QCheckBox("Split 4D modalities into separate layers")
        self.split_channels_cb.setChecked(False)
        brats_layout.addWidget(self.split_channels_cb)

        self.load_case_btn = QPushButton("Load Selected Case")
        self.load_case_btn.setEnabled(False)
        self.load_case_btn.clicked.connect(self._on_load_selected_case)
        brats_layout.addWidget(self.load_case_btn)

        layout.addWidget(brats_group)

        # --- Single NIfTI file loader ---
        single_group = QGroupBox("Single NIfTI File")
        single_layout = QHBoxLayout(single_group)
        self.open_nifti_btn = QPushButton("Open .nii / .nii.gz...")
        self.open_nifti_btn.clicked.connect(self._on_open_single_nifti)
        single_layout.addWidget(self.open_nifti_btn)
        layout.addWidget(single_group)

        # --- FR4 Metadata Inspector ---
        meta_group = QGroupBox("Study Metadata (FR4)")
        meta_layout = QVBoxLayout(meta_group)
        self.metadata_view = QTextEdit()
        self.metadata_view.setReadOnly(True)
        self.metadata_view.setPlaceholderText("Load a study to inspect spatial & header parameters.")
        meta_layout.addWidget(self.metadata_view)
        layout.addWidget(meta_group)

        layout.addStretch()

    def _on_open_dataset_json(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select BraTS dataset.json",
            "",
            "JSON Manifest (dataset.json *.json);;All Files (*)",
        )
        if not file_path:
            return

        try:
            self._dataset = load_brats_dataset_json(Path(file_path))
        except Exception as exc:
            logger.exception("Failed to parse dataset.json: %s", file_path)
            QMessageBox.critical(self, "Error", f"Could not parse dataset.json:\n{exc}")
            return

        self.dataset_label.setText(
            f"<b>{self._dataset.name}</b> ({len(self._dataset.cases)} cases)<br>"
            f"Modalities: {', '.join(self._dataset.modalities.values()) or 'N/A'}"
        )

        self.case_combo.clear()
        for case in self._dataset.cases:
            has_img = case.image_path.exists()
            has_lbl = case.label_path is not None and case.label_path.exists()
            tag = f"[{case.split}" + (" + mask]" if has_lbl else "]")
            if not has_img:
                tag += " (missing)"
            self.case_combo.addItem(f"{case.case_id} {tag}", userData=case)

        has_cases = len(self._dataset.cases) > 0
        self.case_combo.setEnabled(has_cases)
        self.load_case_btn.setEnabled(has_cases)

    def _on_load_selected_case(self) -> None:
        if self._dataset is None:
            return
        case = self.case_combo.currentData()
        if case is None:
            return
        if not case.image_path.exists():
            QMessageBox.warning(self, "File Not Found", f"Image file not found:\n{case.image_path}")
            return

        channel_names = [
            self._dataset.modalities[k]
            for k in sorted(self._dataset.modalities.keys(), key=lambda x: int(x) if x.isdigit() else x)
        ]
        label_path = (
            case.label_path
            if self.load_mask_cb.isChecked() and case.label_path and case.label_path.exists()
            else None
        )
        self._load_volume_into_viewer(
            image_path=case.image_path,
            label_path=label_path,
            channel_names=channel_names or None,
            label_legend=self._dataset.labels,
        )

    def _on_open_single_nifti(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select NIfTI File",
            "",
            "NIfTI Files (*.nii *.nii.gz);;All Files (*)",
        )
        if not file_path:
            return
        self._load_volume_into_viewer(image_path=Path(file_path))

    def _load_volume_into_viewer(
        self,
        image_path: Path,
        label_path: Path | None = None,
        channel_names: list[str] | None = None,
        label_legend: dict[str, str] | None = None,
    ) -> None:
        t0 = time.perf_counter()
        try:
            volume = load_nifti(image_path, channel_names=channel_names)
            mask_volume = load_nifti(label_path) if label_path else None
        except Exception as exc:
            logger.exception("Failed to load NIfTI volume: %s", image_path)
            QMessageBox.critical(self, "Load Error", f"Failed to load NIfTI:\n{exc}")
            return

        elapsed = time.perf_counter() - t0
        self.viewer.layers.clear()

        if volume.data.ndim == 4 and self.split_channels_cb.isChecked():
            for idx in range(volume.data.shape[0]):
                ch_name = (
                    volume.channel_names[idx]
                    if idx < len(volume.channel_names)
                    else f"Channel {idx}"
                )
                self.viewer.add_image(
                    volume.data[idx],
                    name=f"{volume.name} — {ch_name}",
                    scale=volume.napari_scale_zyx,
                    visible=(idx == 0),
                )
            self.viewer.dims.axis_labels = ("Z (Axial)", "Y (Coronal)", "X (Sagittal)")
        else:
            scale = (
                (1.0, *volume.napari_scale_zyx)
                if volume.data.ndim == 4
                else volume.napari_scale_zyx
            )
            self.viewer.add_image(
                volume.data,
                name=volume.name,
                scale=scale,
            )
            if volume.data.ndim == 4:
                self.viewer.dims.axis_labels = (
                    "T / Modality",
                    "Z (Axial)",
                    "Y (Coronal)",
                    "X (Sagittal)",
                )
            else:
                self.viewer.dims.axis_labels = ("Z (Axial)", "Y (Coronal)", "X (Sagittal)")

        mask_volume_cm3: float | None = None
        if mask_volume is not None:
            mask_data = mask_volume.data.astype(np.int32, copy=False)
            self.viewer.add_labels(
                mask_data,
                name=f"{volume.name} — Mask",
                scale=mask_volume.napari_scale_zyx,
                opacity=0.5,
            )
            dx, dy, dz = mask_volume.voxel_spacing_mm
            mask_volume_cm3 = float(np.count_nonzero(mask_data)) * (dx * dy * dz) / 1000.0

        self._update_metadata_panel(volume, elapsed, mask_volume_cm3, label_legend)
        self._index_study_in_db(volume, elapsed)

    def _update_metadata_panel(
        self,
        volume: LoadedVolume,
        elapsed_sec: float,
        mask_volume_cm3: float | None,
        label_legend: dict[str, str] | None,
    ) -> None:
        lines = [
            f"Study: {volume.name}",
            f"Format: {volume.source_format.upper()}",
            f"Load Time: {elapsed_sec:.2f} s",
            f"Raw Shape (X,Y,Z[,T]): {volume.raw_shape_xyzt}",
            f"Napari Shape: {list(volume.data.shape)}",
            f"Voxel Spacing (mm): {[round(v, 3) for v in volume.voxel_spacing_mm]}",
            f"Dtype / Bit Depth: {volume.dtype_name} ({volume.bit_depth}-bit, lossless)",
        ]
        if volume.channel_names:
            lines.append(f"Modalities / Channels: {', '.join(volume.channel_names)}")
        if mask_volume_cm3 is not None:
            lines.append(f"Total Mask Volume (FR6): {mask_volume_cm3:.2f} cm³")
        if label_legend:
            legend_str = ", ".join(f"{k}={v}" for k, v in label_legend.items())
            lines.append(f"Label Classes: {legend_str}")
        self.metadata_view.setPlainText("\n".join(lines))

    def _index_study_in_db(self, volume: LoadedVolume, elapsed_sec: float) -> None:
        """Index the ingested study in PostgreSQL/SQLite and write an INGEST audit event."""
        try:
            modality_str = (
                ",".join(volume.channel_names)[:32] if volume.channel_names else "MRI"
            )
            with self.db.session() as session:
                study = session.scalar(select(Study).where(Study.study_uid == volume.name))
                if study is None:
                    study = Study(
                        study_uid=volume.name,
                        modality=modality_str,
                        source_format=volume.source_format,
                        shape_xyzt=volume.raw_shape_xyzt,
                        voxel_spacing_mm=volume.voxel_spacing_mm,
                        bit_depth=volume.bit_depth,
                        is_deidentified=True,
                        metadata_json=volume.metadata,
                        ingested_by_id=self.current_user.id,
                    )
                    session.add(study)
                    session.flush()
                study_id = study.id

            self.audit_service.record_immediate(
                action=AuditAction.INGEST,
                user_id=self.current_user.id,
                study_id=study_id,
                details={
                    "file_name": volume.path.name,
                    "shape_xyzt": volume.raw_shape_xyzt,
                    "dtype": volume.dtype_name,
                    "load_seconds": round(elapsed_sec, 3),
                },
            )
        except Exception:
            logger.exception("Failed to index study '%s' in database", volume.name)
