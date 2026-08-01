from __future__ import annotations

from pathlib import Path

from aqt import mw
from aqt.qt import (
    QApplication,
    QCloseEvent,
    QComboBox,
    QCompleter,
    QDialog,
    QEvent,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QStringListModel,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QTextEdit,
    QTimer,
    QVBoxLayout,
    QWidget,
    Qt,
)

from .batch_content import BatchContentBlock
from .importer import ImportResult, create_notes
from .parser import parse_delimited_text
from .tag_completion import apply_tag_completion, current_tag_fragment


class FastTagEdit(QLineEdit):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.col = None
        self._all_tags_cache: list[str] | None = None
        self._completer_model = QStringListModel([], self)
        self._completer = QCompleter(self._completer_model, self)
        self._completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self._completer.setCompletionMode(QCompleter.CompletionMode.UnfilteredPopupCompletion)
        self._completer.setFilterMode(Qt.MatchFlag.MatchStartsWith)
        self._completer.setMaxVisibleItems(12)
        self._completer.setWidget(self)
        popup = self._completer.popup()
        popup.setMouseTracking(True)
        popup.viewport().setMouseTracking(True)
        popup.viewport().installEventFilter(self)
        self.textEdited.connect(self._update_suggestions)
        self._completer.activated.connect(self._apply_completion)

    def setCol(self, col) -> None:
        self.col = col
        self._all_tags_cache = None

    def _all_tags(self) -> list[str]:
        if self._all_tags_cache is None:
            assert self.col is not None
            raw_tags = self.col.tags.all()
            self._all_tags_cache = [str(tag) for tag in raw_tags]
        return self._all_tags_cache

    def _update_suggestions(self, _text: str) -> None:
        if self.col is None:
            return
        _start, _end, fragment = current_tag_fragment(self.text(), self.cursorPosition())
        if not fragment.strip():
            self._completer_model.setStringList([])
            self._completer.popup().hide()
            return

        suggestions = list(self.col._backend.complete_tag(input=fragment, match_limit=50))
        lowered_fragment = fragment.lower()
        seen = set(suggestions)
        for tag in self._all_tags():
            if lowered_fragment in tag.lower() and tag not in seen:
                suggestions.append(tag)
                seen.add(tag)
        self._completer_model.setStringList(suggestions)
        if suggestions:
            self._completer.setCompletionPrefix("")
            self._completer.complete()
        else:
            self._completer.popup().hide()

    def _apply_completion(self, completion: str) -> None:
        text, cursor = apply_tag_completion(self.text(), self.cursorPosition(), completion)
        self.blockSignals(True)
        self.setText(text)
        self.setCursorPosition(cursor)
        self.blockSignals(False)

    def eventFilter(self, obj, event) -> bool:
        if obj is self._completer.popup().viewport() and event.type() == QEvent.Type.MouseMove:
            index = self._completer.popup().indexAt(event.pos())
            if index.isValid():
                self._completer.popup().setCurrentIndex(index)
        return super().eventFilter(obj, event)

    def keyPressEvent(self, event) -> None:
        popup = self._completer.popup()
        if popup.isVisible() and event.key() in (Qt.Key.Key_Enter, Qt.Key.Key_Return):
            current = popup.currentIndex()
            if current.isValid():
                self._apply_completion(current.data())
                popup.hide()
                return
        super().keyPressEvent(event)


class BatchContentBlockWidget(QGroupBox):
    def __init__(self, field_names: list[str], parent: QWidget | None = None) -> None:
        super().__init__("Field Content", parent)

        self.field_combo = QComboBox()
        self.field_combo.addItems(field_names)

        self.content_type_combo = QComboBox()
        self.content_type_combo.addItems(["Text", "HTML", "Images"])

        self.position_label = QLabel("Position")
        self.position_combo = QComboBox()
        self.position_combo.addItem("Append After Existing Content", "after")
        self.position_combo.addItem("Insert Before Existing Content", "before")

        self.text_editor = QPlainTextEdit()
        self.text_editor.setPlaceholderText("Text to append to this field for every note")
        self.text_editor.setMinimumHeight(180)

        self.html_editor = QTextEdit()
        self.html_editor.setPlaceholderText("HTML to append to this field for every note")
        self.html_editor.setMinimumHeight(180)

        self.images_editor = QPlainTextEdit()
        self.images_editor.setReadOnly(True)
        self.images_editor.setPlaceholderText("Selected image files will appear here")
        self.images_editor.setMinimumHeight(180)

        self.images_button = QPushButton("Choose Images")
        self.images_count_label = QLabel("No images selected")
        self.remove_button = QPushButton("Remove")

        self.input_stack = QStackedWidget()
        self.input_stack.addWidget(self.text_editor)
        self.input_stack.addWidget(self.html_editor)

        images_widget = QWidget()
        images_layout = QVBoxLayout(images_widget)
        images_layout.setContentsMargins(0, 0, 0, 0)
        images_button_row = QHBoxLayout()
        images_button_row.addWidget(self.images_button)
        images_button_row.addWidget(self.images_count_label)
        images_button_row.addStretch(1)
        images_layout.addLayout(images_button_row)
        images_layout.addWidget(self.images_editor)
        self.input_stack.addWidget(images_widget)

        header_layout = QGridLayout()
        header_layout.addWidget(QLabel("Field"), 0, 0)
        header_layout.addWidget(self.field_combo, 0, 1)
        header_layout.addWidget(QLabel("Content Type"), 0, 2)
        header_layout.addWidget(self.content_type_combo, 0, 3)
        header_layout.addWidget(self.position_label, 1, 0)
        header_layout.addWidget(self.position_combo, 1, 1, 1, 3)
        header_layout.addWidget(self.remove_button, 0, 4, 2, 1)
        header_layout.setColumnStretch(1, 1)
        header_layout.setColumnStretch(3, 1)

        layout = QVBoxLayout(self)
        layout.addLayout(header_layout)
        layout.addWidget(self.input_stack)

        self.content_type_combo.currentIndexChanged.connect(self.input_stack.setCurrentIndex)
        self.content_type_combo.currentIndexChanged.connect(self.update_position_visibility)
        self.images_button.clicked.connect(self.choose_images)
        self._update_images_count_label()
        self.update_position_visibility()

    def set_field_names(self, field_names: list[str]) -> None:
        current = self.field_combo.currentText()
        self.field_combo.clear()
        self.field_combo.addItems(field_names)
        if current:
            index = self.field_combo.findText(current)
            if index >= 0:
                self.field_combo.setCurrentIndex(index)

    def choose_images(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            "Choose Images",
            "",
            "Images (*.png *.jpg *.jpeg *.gif *.webp *.bmp *.svg)",
        )
        if paths:
            paths.sort()
            self.images_editor.setPlainText("\n".join(paths))
            self._update_images_count_label()

    def _update_images_count_label(self) -> None:
        count = len([line for line in self.images_editor.toPlainText().splitlines() if line.strip()])
        if count == 0:
            self.images_count_label.setText("No images selected")
            return
        suffix = "image" if count == 1 else "images"
        self.images_count_label.setText(f"{count} {suffix} selected")

    def to_block(self) -> BatchContentBlock:
        content_type = self.content_type_combo.currentText().lower()
        if content_type == "text":
            payload: str | list[str] = self.text_editor.toPlainText()
        elif content_type == "html":
            payload = self.html_editor.toPlainText()
        else:
            payload = [line.strip() for line in self.images_editor.toPlainText().splitlines() if line.strip()]
        return BatchContentBlock(
            field_name=self.field_combo.currentText(),
            content_type=content_type,
            payload=payload,
            position=str(self.position_combo.currentData()),
        )

    def update_position_visibility(self) -> None:
        show_position = self.content_type_combo.currentText().lower() != "images"
        self.position_label.setVisible(show_position)
        self.position_combo.setVisible(show_position)


class BatchNotesImporterDialog(QDialog):
    def __init__(self, parent=mw) -> None:
        super().__init__(parent)
        self.setWindowTitle("Batch Notes Importer")
        self.is_importing = False
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, True)
        self.setWindowFlag(Qt.WindowType.WindowMinimizeButtonHint, True)
        self.setWindowState(Qt.WindowState.WindowMaximized)

        self.paste_mode_radio = QRadioButton("Paste Content")
        self.file_mode_radio = QRadioButton("Load Text File")
        self.paste_mode_radio.setChecked(True)

        self.source_text = QPlainTextEdit()
        self.source_text.setPlaceholderText("Paste notes here")
        self.file_path_input = QLineEdit()
        self.file_path_input.setPlaceholderText("Choose a text file")
        self.browse_button = QPushButton("Browse...")

        self.separator_combo = QComboBox()
        self.separator_combo.addItem("Tab (default)", "\t")
        self.separator_combo.addItem("Dash (-)", "-")
        self.separator_combo.addItem("Semicolon (;)", ";")
        self.separator_combo.addItem("Comma (,)", ",")
        self.separator_combo.addItem("Pipe (|)", "|")
        self.separator_combo.addItem("Custom", None)
        self.custom_separator_input = QLineEdit()
        self.custom_separator_input.setPlaceholderText("Enter custom separator")
        self.custom_separator_input.hide()

        self.note_type_combo = QComboBox()
        self.deck_combo = QComboBox()
        self.tag_input = FastTagEdit(self)
        self.tag_input.setPlaceholderText("Optional tags separated by spaces")

        self.summary_label = QLabel("No preview available.")
        self.summary_label.setWordWrap(True)
        self.summary_label.setTextInteractionFlags(self.summary_label.textInteractionFlags())

        self.batch_blocks_layout = QVBoxLayout()
        self.batch_blocks_layout.setContentsMargins(0, 0, 0, 0)
        self.batch_blocks_layout.setSpacing(10)

        self.add_block_button = QPushButton("Add Field Content")
        self.import_button = QPushButton("Import Notes")
        self.close_button = QPushButton("Close")
        self.progress_label = QLabel("")
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)

        self._build_ui()
        self.populate_collection_choices()
        self.add_batch_block()
        self._connect_signals()
        self.refresh_source_mode()
        self.refresh_separator_mode()
        self.refresh_preview()
        self.apply_default_window_size()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        settings_group = QGroupBox("Import Settings")
        settings_layout = QGridLayout(settings_group)
        settings_layout.setVerticalSpacing(6)
        settings_layout.addWidget(QLabel("Source"), 0, 0)
        source_mode_row = QHBoxLayout()
        source_mode_row.addWidget(self.paste_mode_radio)
        source_mode_row.addWidget(self.file_mode_radio)
        source_mode_row.addStretch(1)
        settings_layout.addLayout(source_mode_row, 0, 1)

        settings_layout.addWidget(QLabel("Separator"), 0, 2)
        separator_row = QHBoxLayout()
        separator_row.addWidget(self.separator_combo)
        separator_row.addWidget(self.custom_separator_input)
        settings_layout.addLayout(separator_row, 0, 3)

        settings_layout.addWidget(QLabel("Note Type"), 1, 0)
        settings_layout.addWidget(self.note_type_combo, 1, 1)
        settings_layout.addWidget(QLabel("Deck"), 1, 2)
        settings_layout.addWidget(self.deck_combo, 1, 3)
        settings_layout.addWidget(QLabel("Tags"), 2, 0)
        settings_layout.addWidget(self.tag_input, 2, 1, 1, 3)
        settings_layout.setColumnStretch(1, 1)
        settings_layout.setColumnStretch(3, 1)
        settings_group.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)

        splitter = QSplitter()
        splitter.setChildrenCollapsible(False)

        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(10)

        source_group = QGroupBox("Source Content")
        source_layout = QVBoxLayout(source_group)

        file_row = QHBoxLayout()
        file_row.addWidget(self.file_path_input)
        file_row.addWidget(self.browse_button)
        source_layout.addLayout(file_row)
        source_layout.addWidget(self.source_text, 1)
        self.source_text.setMinimumHeight(260)

        summary_group = QGroupBox("Import Summary")
        summary_layout = QVBoxLayout(summary_group)
        summary_layout.addWidget(self.summary_label)

        left_layout.addWidget(source_group, 3)
        left_layout.addWidget(summary_group, 1)

        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(10)

        batch_group = QGroupBox("Field Content For All Notes")
        batch_layout = QVBoxLayout(batch_group)
        batch_header = QHBoxLayout()
        batch_header.addWidget(QLabel("Add shared text, HTML, or images to any target field."))
        batch_header.addStretch(1)
        batch_header.addWidget(self.add_block_button)
        batch_layout.addLayout(batch_header)

        self.batch_scroll_area = QScrollArea()
        self.batch_scroll_area.setWidgetResizable(True)
        scroll_container = QWidget()
        scroll_container.setLayout(self.batch_blocks_layout)
        self.batch_scroll_area.setWidget(scroll_container)
        self.batch_scroll_area.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        batch_layout.addWidget(self.batch_scroll_area, 1)
        right_layout.addWidget(batch_group, 1)

        splitter.addWidget(left_panel)
        splitter.addWidget(right_panel)
        splitter.setStretchFactor(0, 2)
        splitter.setStretchFactor(1, 5)

        footer_row = QHBoxLayout()
        progress_layout = QVBoxLayout()
        progress_layout.setContentsMargins(0, 0, 0, 0)
        progress_layout.addWidget(self.progress_label)
        progress_layout.addWidget(self.progress_bar)
        footer_row.addLayout(progress_layout, 1)
        footer_row.addWidget(self.import_button)
        footer_row.addWidget(self.close_button)

        root.addWidget(settings_group)
        root.addWidget(splitter, 1)
        root.addLayout(footer_row)

    def _connect_signals(self) -> None:
        self.paste_mode_radio.toggled.connect(self.refresh_source_mode)
        self.file_mode_radio.toggled.connect(self.refresh_source_mode)
        self.browse_button.clicked.connect(self.choose_text_file)
        self.separator_combo.currentIndexChanged.connect(self.refresh_separator_mode)
        self.separator_combo.currentIndexChanged.connect(self.refresh_preview)
        self.custom_separator_input.textChanged.connect(self.refresh_preview)
        self.add_block_button.clicked.connect(self.add_batch_block)
        self.close_button.clicked.connect(self.close)
        self.import_button.clicked.connect(self.import_notes)

        self.note_type_combo.currentIndexChanged.connect(self.on_note_type_changed)
        self.note_type_combo.currentIndexChanged.connect(self.refresh_preview)
        self.deck_combo.currentIndexChanged.connect(self.refresh_preview)
        self.source_text.textChanged.connect(self.refresh_preview)
        self.file_path_input.textChanged.connect(self.refresh_preview)

    def refresh_source_mode(self) -> None:
        paste_mode = self.paste_mode_radio.isChecked()
        self.source_text.setEnabled(paste_mode and not self.is_importing)
        self.file_path_input.setEnabled((not paste_mode) and not self.is_importing)
        self.browse_button.setEnabled((not paste_mode) and not self.is_importing)

    def refresh_separator_mode(self) -> None:
        is_custom = self.separator_combo.currentData() is None
        self.custom_separator_input.setVisible(is_custom)
        self.custom_separator_input.setEnabled(is_custom and not self.is_importing)

    def choose_text_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Choose Text File", "", "Text Files (*.txt);;All Files (*)")
        if path:
            self.file_path_input.setText(path)

    def populate_collection_choices(self) -> None:
        self.note_type_combo.clear()
        self.deck_combo.clear()

        for model in sorted(mw.col.models.all(), key=lambda item: item["name"].lower()):
            self.note_type_combo.addItem(model["name"], model["id"])

        for deck in sorted(mw.col.decks.all(), key=lambda item: item["name"].lower()):
            self.deck_combo.addItem(deck["name"], deck["id"])

        self.tag_input.setCol(mw.col)

    def current_field_names(self) -> list[str]:
        model_id = self.note_type_combo.currentData()
        if model_id is None:
            return []
        model = mw.col.models.get(model_id)
        if not model:
            return []
        return [field["name"] for field in model["flds"]]

    def on_note_type_changed(self) -> None:
        field_names = self.current_field_names()
        for index in range(self.batch_blocks_layout.count()):
            widget = self.batch_blocks_layout.itemAt(index).widget()
            if isinstance(widget, BatchContentBlockWidget):
                widget.set_field_names(field_names)

    def current_separator(self) -> str:
        value = self.separator_combo.currentData()
        if value is None:
            return self.custom_separator_input.text()
        return str(value)

    def apply_default_window_size(self) -> None:
        self.resize(900, 700)

    def current_source_text(self) -> str:
        if self.file_mode_radio.isChecked():
            path = self.file_path_input.text().strip()
            if not path:
                return ""
            return Path(path).read_text(encoding="utf-8")
        return self.source_text.toPlainText()

    def refresh_preview(self) -> None:
        try:
            source = self.current_source_text()
            separator = self.current_separator()
        except OSError as exc:
            self.summary_label.setText(f"Cannot read file: {exc}")
            return

        if not source.strip() or not separator:
            self.summary_label.setText("Choose source content and separator to preview import summary.")
            return

        rows, stats = parse_delimited_text(source, separator)
        field_names = self.current_field_names()

        lines = [
            f"Rows to import: {stats.line_count}",
            f"Detected columns: {stats.max_columns}",
            f"Skipped empty lines: {stats.skipped_empty_lines}",
        ]

        if field_names:
            lines.append("")
            lines.append("Field mapping:")
            for index in range(min(stats.max_columns, len(field_names))):
                lines.append(f"Column {index + 1} -> {field_names[index]}")
            if stats.max_columns > len(field_names):
                lines.append("Extra columns will be ignored.")

        self.summary_label.setText("\n".join(lines))

    def add_batch_block(self) -> None:
        block = BatchContentBlockWidget(self.current_field_names(), self)
        block.remove_button.clicked.connect(lambda: self.remove_batch_block(block))
        self.batch_blocks_layout.addWidget(block)
        QApplication.processEvents()
        QTimer.singleShot(0, lambda: self.scroll_to_block(block))

    def scroll_to_block(self, block: QWidget) -> None:
        self.batch_scroll_area.ensureWidgetVisible(block)
        scrollbar = self.batch_scroll_area.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def remove_batch_block(self, block: QWidget) -> None:
        if self.batch_blocks_layout.count() == 1:
            return
        block.setParent(None)
        block.deleteLater()

    def validate_form(self) -> str | None:
        try:
            source = self.current_source_text()
        except OSError as exc:
            return f"Cannot read source file: {exc}"

        if not source.strip():
            return "Source content is required."
        if not self.current_separator():
            return "Separator is required."
        if self.note_type_combo.currentData() is None:
            return "Note type is required."
        if self.deck_combo.currentData() is None:
            return "Deck is required."

        for index in range(self.batch_blocks_layout.count()):
            widget = self.batch_blocks_layout.itemAt(index).widget()
            if not isinstance(widget, BatchContentBlockWidget):
                continue
            block = widget.to_block()
            if block.content_type == "images" and not block.payload:
                return "Each image field content block needs at least one selected image."
            if block.content_type == "images":
                for path in block.payload:
                    if not Path(path).exists():
                        return f"Image file not found: {path}"

        return None

    def collect_blocks(self) -> list[BatchContentBlock]:
        blocks: list[BatchContentBlock] = []
        for index in range(self.batch_blocks_layout.count()):
            widget = self.batch_blocks_layout.itemAt(index).widget()
            if isinstance(widget, BatchContentBlockWidget):
                blocks.append(widget.to_block())
        return blocks

    def set_import_state(self, importing: bool, total_rows: int = 0) -> None:
        self.is_importing = importing

        self.paste_mode_radio.setEnabled(not importing)
        self.file_mode_radio.setEnabled(not importing)
        self.separator_combo.setEnabled(not importing)
        self.note_type_combo.setEnabled(not importing)
        self.deck_combo.setEnabled(not importing)
        self.tag_input.setEnabled(not importing)
        self.add_block_button.setEnabled(not importing)
        self.import_button.setEnabled(not importing)
        self.close_button.setEnabled(not importing)

        self.refresh_source_mode()
        self.refresh_separator_mode()

        for index in range(self.batch_blocks_layout.count()):
            widget = self.batch_blocks_layout.itemAt(index).widget()
            if widget is not None:
                widget.setEnabled(not importing)

        self.progress_bar.setVisible(importing)
        if importing:
            self.progress_bar.setRange(0, max(total_rows, 1))
            self.progress_bar.setValue(0)
            self.progress_label.setText("Importing notes...")
        else:
            self.progress_bar.setValue(0)
            self.progress_label.setText("")

    def update_progress(self, current: int, total: int) -> None:
        self.progress_bar.setRange(0, max(total, 1))
        self.progress_bar.setValue(current)
        self.progress_label.setText(f"Importing notes... {current}/{total}")
        QApplication.processEvents()

    def import_notes(self) -> None:
        error = self.validate_form()
        if error:
            QMessageBox.warning(self, "Batch Notes Importer", error)
            return

        source = self.current_source_text()
        rows, stats = parse_delimited_text(source, self.current_separator())
        field_names = self.current_field_names()
        tags = [tag for tag in self.tag_input.text().split() if tag]

        self.set_import_state(True, len(rows))
        try:
            result = create_notes(
                mw.col,
                self.note_type_combo.currentData(),
                self.deck_combo.currentData(),
                field_names,
                rows,
                tags,
                self.collect_blocks(),
                stats.skipped_empty_lines,
                stats.max_columns > len(field_names),
                progress_callback=self.update_progress,
            )
        finally:
            self.set_import_state(False)

        self.show_result(result)

    def show_result(self, result: ImportResult) -> None:
        lines = [
            f"Created: {result.created}",
            f"Skipped empty lines: {result.skipped_empty}",
            f"Failed rows: {len(result.failed_rows)}",
        ]
        if result.ignored_extra_columns:
            lines.append("Extra parsed columns were ignored.")
        for row_number, reason in result.failed_rows:
            lines.append(f"Row {row_number}: {reason}")
        QMessageBox.information(self, "Batch Notes Importer", "\n".join(lines))

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.is_importing:
            QMessageBox.information(self, "Batch Notes Importer", "Import in progress. Please wait until it finishes.")
            event.ignore()
            return
        super().closeEvent(event)
