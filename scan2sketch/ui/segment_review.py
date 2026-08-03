"""Guided visual review for smart contour segments."""

from __future__ import annotations

from ..i18n import tr
from .icons import apply_named_icons

try:
    from PySide import QtCore, QtGui, QtWidgets
except ImportError:
    try:
        from PySide6 import QtCore, QtGui, QtWidgets
    except ImportError:
        QtCore = QtWidgets = None


if QtWidgets is not None:

    class SegmentReviewPanel(QtWidgets.QGroupBox):
        candidateSelected = QtCore.Signal(str)
        recomputeRequested = QtCore.Signal(str, str)
        splitRequested = QtCore.Signal(str, str)
        mergeRequested = QtCore.Signal(str, str)
        parallelRequested = QtCore.Signal(str)
        relationshipsRequested = QtCore.Signal()
        guideLineRequested = QtCore.Signal(str)
        previewReferenceRequested = QtCore.Signal(str)
        boundariesRequested = QtCore.Signal()
        removeInnerContourRequested = QtCore.Signal(str)

        def __init__(self, parent=None):
            super().__init__(tr("smart.title"), parent)
            self._session = None
            self._section_id = None
            layout = QtWidgets.QVBoxLayout(self)
            self.question = QtWidgets.QLabel(tr("smart.question"))
            self.question.setWordWrap(True)
            layout.addWidget(self.question)
            self.segment_progress = QtWidgets.QLabel("")
            self.segment_progress.setObjectName("reviewProgress")
            layout.addWidget(self.segment_progress)
            self.variants = QtWidgets.QListWidget()
            self.variants.setIconSize(QtCore.QSize(112, 44))
            self.variants.setSpacing(4)
            self.variants.setWordWrap(True)
            self.variants.setMinimumHeight(150)
            layout.addWidget(self.variants)
            self.before_button = QtWidgets.QPushButton(
                tr("smart.hold_original")
            )
            layout.addWidget(self.before_button)
            quality_row = QtWidgets.QHBoxLayout()
            self.quality = QtWidgets.QComboBox()
            self.quality.addItem(tr("smart.fast"), "fast")
            self.quality.addItem(tr("smart.precise"), "precise")
            self.quality.addItem(tr("smart.maximum"), "maximum")
            self.quality.setCurrentIndex(1)
            self.recompute_button = QtWidgets.QPushButton(
                tr("smart.recompute")
            )
            quality_row.addWidget(self.quality, 1)
            quality_row.addWidget(self.recompute_button)
            layout.addLayout(quality_row)
            edit_row = QtWidgets.QHBoxLayout()
            self.split_button = QtWidgets.QPushButton(tr("smart.split"))
            self.merge_button = QtWidgets.QPushButton(tr("smart.merge"))
            self.parallel_button = QtWidgets.QPushButton(tr("smart.parallel"))
            self.boundaries_button = QtWidgets.QPushButton(
                tr("smart.adjust_boundaries")
            )
            edit_row.addWidget(self.split_button)
            edit_row.addWidget(self.merge_button)
            edit_row.addWidget(self.parallel_button)
            edit_row.addWidget(self.boundaries_button)
            layout.addLayout(edit_row)
            self.relationships_button = QtWidgets.QPushButton(
                tr("smart.optimize_relationships")
            )
            self.relationships_button.setObjectName("primaryButton")
            layout.addWidget(self.relationships_button)
            self.guide_button = QtWidgets.QPushButton(
                tr("smart.draw_guide_line")
            )
            layout.addWidget(self.guide_button)
            self.remove_inner_button = QtWidgets.QPushButton(
                tr("smart.remove_inner_contour")
            )
            self.remove_inner_button.setObjectName("dangerButton")
            self.remove_inner_button.setVisible(False)
            layout.addWidget(self.remove_inner_button)
            navigation = QtWidgets.QHBoxLayout()
            self.previous_button = QtWidgets.QPushButton(tr("smart.previous"))
            self.recommended_button = QtWidgets.QPushButton(
                tr("smart.recommended")
            )
            self.recommended_button.setObjectName("primaryButton")
            self.next_button = QtWidgets.QPushButton(tr("smart.next"))
            apply_named_icons(self, {
                "before_button": "select", "recompute_button": "segments",
                "split_button": "segments", "merge_button": "segments",
                "parallel_button": "line", "boundaries_button": "select",
                "relationships_button": "check", "guide_button": "trace",
                "remove_inner_button": "remove", "previous_button": "undo",
                "recommended_button": "check", "next_button": "redo",
            })
            navigation.addWidget(self.previous_button)
            navigation.addWidget(self.recommended_button)
            navigation.addWidget(self.next_button)
            layout.addLayout(navigation)
            self.variants.itemClicked.connect(self._item_selected)
            self.variants.itemActivated.connect(self._item_selected)
            self.previous_button.clicked.connect(lambda: self.navigate(-1))
            self.next_button.clicked.connect(lambda: self.navigate(1))
            self.recommended_button.clicked.connect(self.select_recommended)
            self.recompute_button.clicked.connect(self._request_recompute)
            self.split_button.clicked.connect(self._request_split)
            self.merge_button.clicked.connect(self._request_merge)
            self.parallel_button.clicked.connect(self._request_parallel)
            self.before_button.pressed.connect(self._preview_original)
            self.before_button.released.connect(self._preview_selected)
            self.boundaries_button.clicked.connect(self.boundariesRequested.emit)
            self.relationships_button.clicked.connect(
                self.relationshipsRequested.emit
            )
            self.guide_button.clicked.connect(self._request_guide_line)
            self.remove_inner_button.clicked.connect(
                lambda: self.removeInnerContourRequested.emit(
                    self._section_id or ""
                )
            )
            self._install_tooltips()
            self.setVisible(False)

        def _install_tooltips(self):
            tips = {
                self.before_button: "tip.segment_original",
                self.recompute_button: "tip.segment_recompute",
                self.split_button: "tip.segment_split",
                self.merge_button: "tip.segment_merge",
                self.parallel_button: "tip.segment_parallel",
                self.boundaries_button: "tip.segment_boundaries",
                self.relationships_button: "tip.segment_relationships",
                self.guide_button: "tip.trace_edge",
                self.remove_inner_button: "tip.remove_inner_contour",
                self.previous_button: "tip.segment_previous",
                self.recommended_button: "tip.segment_recommended",
                self.next_button: "tip.segment_next",
            }
            for control, key in tips.items():
                control.setToolTip(tr(key))
            self.quality.setToolTip(tr("tip.segment_quality"))
            self.variants.setToolTip(tr("tip.segment_variants"))

        def set_session(self, session, preferred_reference=None):
            self._session = session
            plan = session.geometry.metadata.get("active_segment_hybrid", {})
            sections = plan.get("sections", [])
            if not sections:
                self._section_id = None
                self.setVisible(False)
                return
            preferred_section = None
            if preferred_reference and preferred_reference.startswith("segment:"):
                preferred_section = preferred_reference.split(":", 2)[1]
            ids = [section["id"] for section in sections]
            self._section_id = (
                preferred_section if preferred_section in ids
                else self._section_id if self._section_id in ids
                else ids[0]
            )
            self.setVisible(True)
            self._refresh()

        def set_guided_mode(self, guided):
            """Keep only the repeatable per-segment actions in guided mode."""
            for control in (
                self.split_button,
                self.merge_button,
                self.parallel_button,
                self.boundaries_button,
                self.relationships_button,
            ):
                control.setVisible(not guided)

        def _plan(self):
            if self._session is None:
                return {}
            return self._session.geometry.metadata.get("active_segment_hybrid", {})

        @property
        def current_section_id(self):
            return self._section_id

        def _section(self):
            return next(
                (
                    section for section in self._plan().get("sections", [])
                    if section["id"] == self._section_id
                ),
                None,
            )

        def _refresh(self):
            section = self._section()
            self.variants.clear()
            if section is None:
                self.setVisible(False)
                return
            sections = self._plan()["sections"]
            position = sections.index(section) + 1
            self.segment_progress.setText(tr(
                "smart.progress", current=position, total=len(sections)
            ) + " · " + tr(
                f"smart.semantic_{section.get('semantic_kind', 'freeform')}"
            ))
            relationships = [
                relation
                for relation in self._plan().get("relationships", [])
                if section["id"] in relation.get("section_ids", [])
            ]
            parallel = [
                relation for relation in relationships
                if relation.get("kind") == "parallel"
            ]
            symmetric = [
                relation for relation in relationships
                if relation.get("kind") == "symmetric_pair"
            ]
            equal = [
                relation for relation in relationships
                if relation.get("kind") == "equal_length"
            ]
            tangent = [
                relation for relation in relationships
                if relation.get("kind") == "tangent_transition"
            ]
            if parallel:
                self.question.setText(tr(
                    "smart.parallel_question",
                    difference=min(
                        relation["angle_difference_deg"]
                        for relation in parallel
                    ),
                ))
            elif symmetric:
                self.question.setText(tr("smart.symmetric_question"))
            elif equal:
                self.question.setText(tr("smart.equal_length_question"))
            elif tangent:
                self.question.setText(tr("smart.tangent_question"))
            else:
                self.question.setText(tr("smart.question"))
            self.parallel_button.setEnabled(bool(parallel))
            self.relationships_button.setEnabled(bool(
                self._plan().get("relationships")
                or self._session.geometry.circles
            ))
            source = next(
                item for item in section["candidates"] if item["kind"] == "source"
            )
            self.split_button.setEnabled(len(source.get("points_mm", [])) >= 4)
            self.merge_button.setEnabled(len(sections) > 2)
            # Inner loops participate fully in candidate selection and local
            # recalculation. Topology-changing boundary operations remain
            # scoped to the outer loop until cross-loop editing is requested.
            inner_section = section.get("loop_role") == "inner"
            self.remove_inner_button.setVisible(inner_section)
            if inner_section:
                self.split_button.setEnabled(False)
                self.merge_button.setEnabled(False)
                self.parallel_button.setEnabled(False)
                self.boundaries_button.setEnabled(False)
            selected_id = section.get("selected_candidate_id")
            for candidate in section["candidates"]:
                if candidate.get("exact_user_path"):
                    kind = tr("segment.kind_user_path")
                elif candidate.get("guided_by_user"):
                    kind = tr("segment.kind_guided_edge")
                else:
                    kind = tr(f"segment.kind_{candidate['kind']}")
                displacement = float(
                    candidate.get("maximum_displacement_mm", 0.0)
                )
                uncertainty = float(candidate.get(
                    "uncertainty_mm",
                    candidate.get("rms_residual_mm", 0.0),
                ))
                elements = int(candidate.get(
                    "element_count",
                    1 if candidate["kind"] in {"line", "arc", "spline"}
                    else max(1, len(candidate.get("points_mm", [])) - 1),
                ))
                item = QtWidgets.QListWidgetItem(
                    tr(
                        "smart.variant",
                        kind=kind,
                        displacement=displacement,
                        uncertainty=uncertainty,
                        elements=elements,
                    )
                )
                item.setIcon(self._preview_icon(candidate))
                item.setSizeHint(QtCore.QSize(320, 68))
                item.setData(QtCore.Qt.UserRole, candidate["id"])
                item.setToolTip(candidate.get("provenance", ""))
                self.variants.addItem(item)
                if candidate["id"] == selected_id:
                    self.variants.setCurrentItem(item)

        @staticmethod
        def _preview_icon(candidate):
            pixmap = QtGui.QPixmap(112, 44)
            pixmap.fill(QtCore.Qt.transparent)
            points = candidate.get("points_mm", [])
            if len(points) < 2:
                return QtGui.QIcon(pixmap)
            xs = [float(point[0]) for point in points]
            ys = [float(point[1]) for point in points]
            width = max(max(xs) - min(xs), 1e-9)
            height = max(max(ys) - min(ys), 1e-9)
            scale = min(102.0 / width, 34.0 / height)
            painter = QtGui.QPainter(pixmap)
            painter.setRenderHint(QtGui.QPainter.Antialiasing)
            pen = QtGui.QPen(QtGui.QColor(66, 133, 255))
            pen.setWidthF(2.2)
            painter.setPen(pen)
            path = QtGui.QPainterPath()
            for index, (x, y) in enumerate(zip(xs, ys)):
                px = 5.0 + (x - min(xs)) * scale
                py = 39.0 - (y - min(ys)) * scale
                if index == 0:
                    path.moveTo(px, py)
                else:
                    path.lineTo(px, py)
            painter.drawPath(path)
            painter.end()
            return QtGui.QIcon(pixmap)

        def select_reference(self, reference):
            if not reference.startswith("segment:"):
                return False
            _prefix, section_id, candidate_id = reference.split(":", 2)
            ids = [section["id"] for section in self._plan().get("sections", [])]
            if section_id not in ids:
                return False
            self._section_id = section_id
            self._refresh()
            for row in range(self.variants.count()):
                item = self.variants.item(row)
                if item.data(QtCore.Qt.UserRole) == candidate_id:
                    self.variants.setCurrentItem(item)
                    break
            return True

        def _item_selected(self, item):
            candidate_id = item.data(QtCore.Qt.UserRole)
            self.candidateSelected.emit(
                f"segment:{self._section_id}:{candidate_id}"
            )

        def navigate(self, direction):
            sections = self._plan().get("sections", [])
            if not sections:
                return False
            ids = [section["id"] for section in sections]
            current = ids.index(self._section_id)
            self._section_id = ids[(current + direction) % len(ids)]
            self._refresh()
            section = self._section()
            reference = (
                f"segment:{self._section_id}:"
                f"{section['selected_candidate_id']}"
            )
            self.candidateSelected.emit(reference)
            return True

        def select_recommended(self):
            section = self._section()
            if section is None:
                return False
            reference = (
                f"segment:{section['id']}:"
                f"{section['recommended_candidate_id']}"
            )
            self.candidateSelected.emit(reference)
            self.select_reference(reference)
            return True

        def _request_recompute(self):
            if self._section_id is None:
                return
            self.recomputeRequested.emit(
                self._section_id, str(self.quality.currentData())
            )

        def _request_split(self):
            if self._section_id is not None:
                self.splitRequested.emit(
                    self._section_id, str(self.quality.currentData())
                )

        def _request_merge(self):
            if self._section_id is not None:
                self.mergeRequested.emit(
                    self._section_id, str(self.quality.currentData())
                )

        def _request_parallel(self):
            if self._section_id is not None:
                self.parallelRequested.emit(self._section_id)

        def _request_guide_line(self):
            if self._section_id is not None:
                self.guideLineRequested.emit(self._section_id)

        def _preview_original(self):
            section = self._section()
            if section is None:
                return
            source = next(
                candidate for candidate in section["candidates"]
                if candidate["kind"] == "source"
            )
            self.previewReferenceRequested.emit(
                f"segment:{section['id']}:{source['id']}"
            )

        def _preview_selected(self):
            section = self._section()
            if section is not None:
                self.previewReferenceRequested.emit(
                    f"segment:{section['id']}:"
                    f"{section['selected_candidate_id']}"
                )

else:

    class SegmentReviewPanel:
        def __init__(self, *args, **kwargs):
            raise RuntimeError("SegmentReviewPanel requires FreeCAD PySide.")
