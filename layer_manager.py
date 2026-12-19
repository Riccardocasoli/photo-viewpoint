"""One entry point for layer selection, creation, imports, styles and metadata."""
from pathlib import Path
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import (QDialog,QVBoxLayout,QFormLayout,QComboBox,QPushButton,
    QDialogButtonBox,QLineEdit,QHBoxLayout,QFileDialog,QCheckBox,QLabel,QRadioButton,
    QGroupBox,QMessageBox,QApplication)
from qgis.core import QgsProject
from .i18n import tr
from .layout_photos import compatible
from .photo_scan import scan_photos


class FolderImportDialog(QDialog):
    def __init__(self,parent):
        super().__init__(parent)
        self.setWindowTitle(tr('Import photos from folder'))
        outer=QVBoxLayout(self)
        form=QFormLayout()
        row=QHBoxLayout()
        self.directory=QLineEdit(QgsProject.instance().homePath(),self)
        browse=QPushButton(tr('Browse…'),self)
        browse.clicked.connect(self.browse)
        row.addWidget(self.directory);row.addWidget(browse)
        form.addRow(tr('Photo folder:'),row);outer.addLayout(form)
        self.recursive=QCheckBox(tr('Include subfolders'),self)
        outer.addWidget(self.recursive)
        note=QLabel(tr('Supported image files are listed for review before import. Symbolic links are skipped.'),self)
        note.setWordWrap(True);outer.addWidget(note)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel,self)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr('OK'))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr('Cancel'))
        buttons.accepted.connect(self.accept);buttons.rejected.connect(self.reject);outer.addWidget(buttons)
        self.paths=[]

    def browse(self):
        directory=QFileDialog.getExistingDirectory(self,tr('Choose photo folder'),self.directory.text())
        if directory:self.directory.setText(directory)

    def accept(self):
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            self.paths=scan_photos(self.directory.text(),self.recursive.isChecked())
        except (OSError,ValueError) as error:
            QMessageBox.warning(self,tr('Photo viewpoint'),tr(str(error)))
            return
        finally:
            QApplication.restoreOverrideCursor()
        if not self.paths:
            QMessageBox.information(self,tr('Photo viewpoint'),tr('No supported photos were found in this folder.'))
            return
        super().accept()


class MetadataOptions(QDialog):
    def __init__(self,parent,selected):
        super().__init__(parent)
        self.setWindowTitle(tr('Read / update photo metadata'))
        outer=QVBoxLayout(self)
        self.fill=QRadioButton(tr('Fill empty fields only (recommended)'),self)
        self.replace=QRadioButton(tr('Replace existing metadata values'),self)
        self.fill.setChecked(True)
        outer.addWidget(self.fill);outer.addWidget(self.replace)
        self.captions=QCheckBox(tr('Also replace non-empty captions from the image description'),self)
        self.captions.setEnabled(False)
        self.replace.toggled.connect(self.captions.setEnabled)
        outer.addWidget(self.captions)
        self.selected=QCheckBox(tr('Selected viewpoints only'),self)
        self.selected.setEnabled(selected>0);self.selected.setChecked(selected>0)
        outer.addWidget(self.selected)
        note=QLabel(tr('Original image files and viewpoint geometry are never modified. Save layer edits afterwards.'),self)
        note.setWordWrap(True);outer.addWidget(note)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel,self)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr('OK'))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr('Cancel'))
        buttons.accepted.connect(self.accept);buttons.rejected.connect(self.reject);outer.addWidget(buttons)

    def accept(self):
        if self.replace.isChecked():
            answer=QMessageBox.question(self,tr('Replace metadata?'),tr('Existing source metadata will be replaced; values missing in the photo may be cleared. Continue?'),QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)
            if answer!=QMessageBox.StandardButton.Yes:return
        super().accept()


class LayerManager(QDialog):
    def __init__(self,plugin):
        super().__init__(plugin.iface.mainWindow())
        self.plugin=plugin
        self.setWindowTitle(tr('Manage viewpoint layers'))
        self.resize(550,530)
        outer=QVBoxLayout(self)
        self.layers=QComboBox(self)
        outer.addWidget(QLabel(tr('Existing viewpoint layer:'),self));outer.addWidget(self.layers)
        new=QPushButton(tr('Create new Viewpoints layer'),self)
        new.clicked.connect(self.create_layer);outer.addWidget(new)
        self.actions=[]
        for title,callback in [('Create viewpoint then link photo',lambda:self.launch(lambda:plugin.activate(False))),
                               ('Import selected photo files…',lambda:self.launch(plugin.import_photos)),
                               ('Import photos from folder',lambda:self.launch(plugin.import_folder)),
                               ('Apply viewpoint style',lambda:self.with_layer(lambda:plugin.apply_style(parent=self))),
                               ('Read / update photo metadata',lambda:self.launch(plugin.read_metadata)),
                               ('Update photo EXIF from ViewpointLayer',self.backfill),
                               ('Set up viewpoint info form',self.setup_form)]:
            button=QPushButton(tr(title),self);button.clicked.connect(callback)
            self.actions.append(button);outer.addWidget(button)
        note=QLabel(tr('Use QGIS Identify Features to open the viewpoint form. For automatic opening, enable Auto open form for single feature results in Identify Settings.'),self)
        note.setWordWrap(True);outer.addWidget(note)
        outer.addStretch(1)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Close,self)
        buttons.button(QDialogButtonBox.StandardButton.Close).setText(tr('Chiudi'))
        buttons.rejected.connect(self.reject);outer.addWidget(buttons)
        self.layers.currentIndexChanged.connect(self.update_selection)
        self.refresh()

    def refresh(self):
        self.layers.blockSignals(True)
        self.layers.clear()
        for layer in QgsProject.instance().mapLayers().values():
            if compatible(layer):
                self.layers.addItem(layer.name(),layer.id())
        layer=self.plugin.iface.activeLayer()
        if layer is not None:
            index=self.layers.findData(layer.id())
            if index>=0:self.layers.setCurrentIndex(index)
        self.layers.blockSignals(False)
        self.update_selection()

    def update_selection(self,*args):
        layer=QgsProject.instance().mapLayer(self.layers.currentData() or '')
        for button in self.actions:button.setEnabled(layer is not None)
        if layer is not None:self.plugin.iface.setActiveLayer(layer)

    def with_layer(self,callback):
        self.update_selection()
        callback()
        self.refresh()

    def launch(self,callback):
        self.update_selection()
        self.accept()
        callback()

    def create_layer(self):
        self.plugin.create_layer(parent=self)
        self.refresh()

    def setup_form(self):
        layer=QgsProject.instance().mapLayer(self.layers.currentData() or '')
        if layer is None:return
        from .viewpoint_form import configure_form
        try:
            if not configure_form(layer):
                answer=QMessageBox.question(self,tr('Replace the existing form?'),tr('This layer has a custom form. Replace its form configuration with the viewpoint form?'),QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)
                if answer!=QMessageBox.StandardButton.Yes:return
                configure_form(layer,force=True)
        except Exception as error:
            QMessageBox.warning(self,tr('Photo viewpoint'),str(error))
            return
        QMessageBox.information(self,tr('Photo viewpoint'),tr('Viewpoint form configured. Save the project and open a feature form with Identify Features.'))

    def backfill(self):
        layer=QgsProject.instance().mapLayer(self.layers.currentData() or '')
        if layer is None:return
        from .exif_backfill import BackfillDialog
        BackfillDialog(layer,self).exec()
