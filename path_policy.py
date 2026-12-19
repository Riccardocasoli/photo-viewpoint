"""Project-scoped selection of relative or absolute photo references."""
from qgis.core import QgsProject
from qgis.PyQt.QtWidgets import (QWidget,QFormLayout,QComboBox,QLabel,QDialog,
                                 QVBoxLayout,QDialogButtonBox,QMessageBox)
from qgis.PyQt.QtCore import Qt
from .photo_paths import storage_reference
from .i18n import tr


class PathPolicy(QWidget):
    def __init__(self,parent=None):
        super().__init__(parent)
        layout=QFormLayout(self)
        layout.setContentsMargins(0,0,0,0)
        self.mode=QComboBox(self)
        self.mode.addItem(tr('Relative to the saved QGIS project'), 'relative')
        self.mode.addItem(tr('Absolute path on this computer'), 'absolute')
        project=QgsProject.instance()
        preferred,_=project.readEntry('PhotoViewpoint','pathMode','')
        if preferred not in ('relative','absolute'):
            preferred='relative' if project.fileName() else 'absolute'
        self.mode.setCurrentIndex(self.mode.findData(preferred))
        layout.addRow(tr('Store photo paths as:'),self.mode)
        note=QLabel(tr('Relative paths remain portable when the project and photo folders are moved together. Web URLs are kept unchanged.'),self)
        note.setWordWrap(True)
        layout.addRow(note)

    def convert(self,reference,layer_source=''):
        return storage_reference(reference,self.mode.currentData(),QgsProject.instance().fileName(),layer_source)

    def remember(self):
        QgsProject.instance().writeEntry('PhotoViewpoint','pathMode',self.mode.currentData())


def choose_reference(parent,filename,layer_source=''):
    dialog=QDialog(parent)
    dialog.setWindowTitle(tr('Store photo reference'))
    outer=QVBoxLayout(dialog)
    label=QLabel(filename,dialog);label.setTextFormat(Qt.TextFormat.PlainText);label.setWordWrap(True)
    outer.addWidget(label)
    policy=PathPolicy(dialog);outer.addWidget(policy)
    preview=QLabel(dialog);preview.setTextFormat(Qt.TextFormat.PlainText);preview.setWordWrap(True)
    outer.addWidget(preview)
    buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel,dialog)
    buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr('OK'))
    buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr('Cancel'))
    outer.addWidget(buttons)
    result=[]
    def refresh(*args):
        try:preview.setText(policy.convert(filename,layer_source))
        except ValueError as error:preview.setText(str(error))
    def accept():
        try:value=policy.convert(filename,layer_source)
        except ValueError as error:
            QMessageBox.warning(dialog,tr('Photo viewpoint'),str(error));return
        result.append(value);policy.remember();dialog.accept()
    policy.mode.currentIndexChanged.connect(refresh)
    buttons.accepted.connect(accept);buttons.rejected.connect(dialog.reject)
    refresh()
    return result[0] if dialog.exec()==QDialog.DialogCode.Accepted else None
