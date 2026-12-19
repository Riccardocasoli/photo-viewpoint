"""Per-record inclusion in generated layout callouts (missing/NULL means enabled)."""
from html import escape
from qgis.core import QgsField, QgsDefaultValue, QgsEditorWidgetSetup, QgsVariantUtils
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import (QDialog, QVBoxLayout, QLabel, QTableWidget,
    QTableWidgetItem, QDialogButtonBox, QMessageBox, QPushButton, QHBoxLayout)
from .compat import FIELD_INT
from .schema import field_name
from .i18n import tr

FIELD = 'in_layout'


def included(feature):
    if feature.fields().indexFromName(FIELD) < 0:
        return True
    value = feature[FIELD]
    return True if QgsVariantUtils.isNull(value) else str(value).strip().lower() not in ('0', 'false', 'no')


def configure(layer):
    index = layer.fields().indexFromName(FIELD)
    if index < 0:
        return
    layer.setFieldAlias(index, tr('Include in layout'))
    layer.setDefaultValueDefinition(index, QgsDefaultValue('1'))
    layer.setEditorWidgetSetup(index, QgsEditorWidgetSetup('CheckBox',
        {'CheckedState': '1', 'UncheckedState': '0', 'AllowNullState': True}))


def ensure_field(layer):
    index = layer.fields().indexFromName(FIELD)
    if index >= 0:
        if layer.fields().field(index).type() != FIELD_INT:
            raise ValueError(tr('The in_layout field must be an integer.'))
        configure(layer)
        return
    if layer.readOnly() or (not layer.isEditable() and not layer.startEditing()):
        raise ValueError(tr('The layer cannot be edited.'))
    if not layer.addAttribute(QgsField(FIELD, FIELD_INT)):
        raise ValueError(tr('Cannot add metadata field: ') + FIELD)
    configure(layer)


class LayoutSelection(QDialog):
    def __init__(self, layer, parent):
        super().__init__(parent)
        self.layer = layer
        self.setWindowTitle(tr('Choose photos for layout'))
        self.resize(1050, 550)
        outer = QVBoxLayout(self)
        note = QLabel(tr('Checked viewpoints are included in Generate / Update. Unchecked viewpoints remain on the map; their generated photo, caption and leader are removed on the next update. This choice applies to every layout using this layer. Save layer edits to keep it.'), self)
        note.setWordWrap(True); outer.addWidget(note)
        self.table = QTableWidget(0, 5, self)
        self.table.setHorizontalHeaderLabels([tr('Include in layout'),tr('Code'),tr('Title'),tr('Description'),tr('Photo')])
        self.table.setSortingEnabled(False)
        self.rows = list(layer.getFeatures())
        self.table.setRowCount(len(self.rows))
        for row, feature in enumerate(self.rows):
            check = QTableWidgetItem('')
            check.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            check.setCheckState(Qt.CheckState.Checked if included(feature) else Qt.CheckState.Unchecked)
            self.table.setItem(row, 0, check)
            for col, key in [(1,'code'),(2,'Titolo'),(3,'descrizione'),(4,'photo_path')]:
                name=field_name(feature,key)
                value=feature[name] if feature.fields().indexFromName(name)>=0 else None
                text='' if QgsVariantUtils.isNull(value) else str(value)
                item=QTableWidgetItem(text)
                item.setToolTip('<qt>'+escape(text).replace('\n','<br>')+'</qt>')
                item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                self.table.setItem(row, col, item)
        self.table.setWordWrap(False)
        self.table.resizeColumnsToContents()
        for column in range(1,5):
            self.table.setColumnWidth(column,min(300,max(100,self.table.columnWidth(column))))
        self.table.horizontalHeader().setStretchLastSection(True)
        outer.addWidget(self.table)
        row = QHBoxLayout()
        for text, state in [('Select all', Qt.CheckState.Checked), ('Clear all', Qt.CheckState.Unchecked)]:
            button = QPushButton(tr(text), self)
            button.clicked.connect(lambda checked=False, state=state: self.set_all(state))
            row.addWidget(button)
        outer.addLayout(row)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel, self)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr('OK'))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr('Cancel'))
        buttons.accepted.connect(self.accept); buttons.rejected.connect(self.reject); outer.addWidget(buttons)

    def set_all(self, state):
        for row in range(self.table.rowCount()):
            self.table.item(row, 0).setCheckState(state)

    def accept(self):
        layer = self.layer
        try:
            if layer.readOnly() or (not layer.isEditable() and not layer.startEditing()):
                raise ValueError(tr('The layer cannot be edited.'))
            layer.beginEditCommand(tr('Choose photos for layout'))
            try:
                ensure_field(layer)
                index = layer.fields().indexFromName(FIELD)
                for row, feature in enumerate(self.rows):
                    value = 1 if self.table.item(row, 0).checkState() == Qt.CheckState.Checked else 0
                    if not layer.changeAttributeValue(feature.id(), index, value):
                        raise ValueError(tr('Layout inclusion update failed.'))
                layer.endEditCommand()
            except Exception:
                layer.destroyEditCommand()
                raise
        except Exception as error:
            QMessageBox.warning(self, tr('Photo viewpoint'), str(error))
            return
        super().accept()
