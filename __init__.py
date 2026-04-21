from __future__ import annotations

try:
    from aqt import mw
    from aqt.qt import QAction
except ImportError:  # pragma: no cover - lets local tests import package safely
    mw = None
else:
    from .dialog import BatchNotesImporterDialog

    def open_batch_notes_importer() -> None:
        dialog = BatchNotesImporterDialog(mw)
        dialog.exec()


    action = QAction("Batch Notes Importer", mw)
    action.triggered.connect(open_batch_notes_importer)
    mw.form.menuTools.addAction(action)
