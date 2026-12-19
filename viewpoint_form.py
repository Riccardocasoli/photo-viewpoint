"""Qt Designer form generation and native QgsAttributeForm integration."""
import hashlib
from html import escape
from pathlib import Path

from qgis.PyQt import sip
from qgis.PyQt.QtCore import Qt, QEvent, QObject, QUrl
from qgis.PyQt.QtGui import QDesktopServices, QImageReader, QPixmap
from qgis.PyQt.QtWidgets import (QGraphicsScene, QGraphicsView, QPushButton,
                                 QLabel, QFileDialog, QMessageBox, QDialog)
from qgis.core import QgsApplication, QgsProject, Qgis, QgsPythonRunner
from qgis.gui import QgsAttributeForm

from .i18n import tr
from .compat import FORM_AUTO, FORM_UI, FORM_ENVIRONMENT, FORM_NO_SOURCE
from .schema import field_name
from .photo_paths import resolve_photo
from .path_policy import choose_reference
from .photo_metadata import photo_metadata, metadata_changes

FORM_VERSION = '0.9.8'
GROUPS = [('Identity and description', ['code','Titolo','descrizione','caption','note']),
          ('Photograph', ['photo_path','photo_filename']),
          ('Viewpoint', ['azimuth','fov','distance','distGPS','vp_status']),
          ('GPS / EXIF', ['gps_lat','gps_lon','gps_alt','gps_dir','gps_dref','gps_datum',
                          'gps_x','gps_y','exif_date','exif_cam','exif_stat']),
          ('Layout', ['in_layout','pf_x','pf_y','pf_map','dimX','dimY'])]


def generated_ui(layer, directory=None):
    template = (Path(__file__).parent/'forms/viewpoint.ui').read_text(encoding='utf-8')
    fields = layer.fields()
    groups, used = [], set()
    for title, requested in GROUPS:
        names = [field_name(layer, name) for name in requested]
        names = [name for name in names if fields.indexFromName(name)>=0 and name not in used]
        if names:
            groups.append((title,names))
            used.update(names)
    other = [field.name() for field in fields if field.name() not in used]
    if other:
        groups.append(('Other fields',other))
    pages = []
    for number,(title,names) in enumerate(groups):
        rows = []
        for row,name in enumerate(names):
            index = fields.indexFromName(name)
            label = tr(layer.attributeDisplayName(index))
            widget = 'QCheckBox' if name=='in_layout' else 'QTextEdit' if name in (field_name(layer,'caption'),field_name(layer,'descrizione'),'note') else 'QLineEdit'
            rows.append(f'<item row="{row}" column="0"><widget class="QLabel" name="label_{number}_{row}"><property name="text"><string>{escape(label)}</string></property></widget></item>'
                        f'<item row="{row}" column="1"><widget class="{widget}" name="{escape(name,quote=True)}"/></item>')
        pages.append(f'<widget class="QWidget" name="tab_{number}"><attribute name="title"><string>{escape(tr(title))}</string></attribute>'
                     f'<layout class="QFormLayout" name="fields_{number}">{"".join(rows)}</layout></widget>')
    content = template.replace('<!--ATTRIBUTE_TABS-->',''.join(pages))
    digest = hashlib.sha256(content.encode('utf-8')).hexdigest()[:20]
    root = Path(directory) if directory else Path(QgsApplication.qgisSettingsDirPath())/'photo_viewpoint/forms'
    root.mkdir(parents=True,exist_ok=True)
    target = root/f'viewpoint_{digest}.ui'
    if not target.is_file() or target.read_text(encoding='utf-8') != content:
        target.write_text(content,encoding='utf-8')
    return str(target)


def configure_form(layer, force=False, directory=None):
    config = layer.editFormConfig()
    hook = config.initFunction()
    owned = (bool(layer.customProperty('photo_viewpoint/form',False))
             or hook in ('qgis.utils.photo_viewpoint_init', 'photo_viewpoint_init')
             or hook.endswith('.viewpoint_form.init_form'))
    if not force and not owned and (config.layout()!=FORM_AUTO
                                    or config.initFunction()):
        return False
    config.setUiForm(generated_ui(layer,directory))
    config.setLayout(FORM_UI)
    # Import the installed module in the embedded interpreter too. Older QGIS
    # evaluates the qualified function directly in that namespace.
    if QgsPythonRunner.isValid():
        if not QgsPythonRunner.run('import ' + __name__):
            raise RuntimeError(tr('Could not initialize the viewpoint form module.'))
    config.setInitCode('')
    config.setInitFilePath('')
    config.setInitFunction(__name__ + '.init_form')
    config.setInitCodeSource(FORM_ENVIRONMENT)
    layer.setEditFormConfig(config)
    layer.setCustomProperty('photo_viewpoint/form',FORM_VERSION)
    return True


def fallback_form(layer):
    """Keep the attribute table usable if our optional photo form cannot load."""
    config=layer.editFormConfig()
    hook=config.initFunction()
    if not (layer.customProperty('photo_viewpoint/form',False)
            or hook in ('qgis.utils.photo_viewpoint_init','photo_viewpoint_init')
            or hook.endswith('.viewpoint_form.init_form')):
        return False
    config.setInitFunction('')
    config.setInitCode('')
    config.setInitFilePath('')
    config.setInitCodeSource(FORM_NO_SOURCE)
    config.setUiForm('')
    config.setLayout(FORM_AUTO)
    layer.setEditFormConfig(config)
    layer.setCustomProperty('photo_viewpoint/form','repair-needed')
    return True


def photo_reference(feature, layer=None):
    """Form callbacks can precede feature binding (e.g. attribute-table setup).

    Resolve against the feature's own fields, not another schema's indices.
    Only fall back to a real stored feature when the supplied feature is valid.
    """
    if feature is None:
        return ''
    try:
        name = field_name(feature, 'photo_path')
        index = feature.fields().indexFromName(name)
        if 0 <= index < len(feature.attributes()):
            value = feature.attribute(index)
            return value if isinstance(value, str) else ''
        if layer is not None and feature.isValid():
            stored = layer.getFeature(feature.id())
            if stored.isValid():
                return photo_reference(stored)
    except RuntimeError:
        # A form may emit a final callback while its layer is being removed.
        return ''
    return ''


def init_form(dialog, layer, feature):
    """Called by QGIS when a native feature form opens (including Identify)."""
    form = dialog if isinstance(dialog,QgsAttributeForm) else dialog.findChild(QgsAttributeForm)
    if form is None:
        return
    existing = getattr(form,'_photo_controller',None) or form.findChild(QObject,'PhotoViewpointController')
    if existing is not None and existing.active:
        form._photo_controller=existing
        existing.load_reference(photo_reference(feature,layer))
        existing.update_editable()
        return
    if existing is not None:
        existing.deleteLater()
    if form.findChild(QGraphicsView,'imageView') is None:
        return
    form._photo_controller = PhotoFormController(form,layer,feature)


class PhotoFormController(QObject):
    def __init__(self,form,layer,feature=None):
        super().__init__(form)
        self.setObjectName('PhotoViewpointController')
        self.active=True
        self.form,self.layer = form,layer
        self.view=form.findChild(QGraphicsView,'imageView')
        self.scene=QGraphicsScene(self.view)
        self.view.setScene(self.scene)
        self.view.destroyed.connect(self.invalidate)
        self.scene.destroyed.connect(self.invalidate)
        self.form.destroyed.connect(self.invalidate)
        self.view.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.viewport = self.view.viewport()
        self.viewport.installEventFilter(self)
        self.fitted=True
        self.path,self.remote=None,None
        self.has_image=False
        self.path_label=form.findChild(QLabel,'imagePath')
        for name,text in [('photoHeading','Photograph'),('panHint','Drag the image to pan. Use + / − to zoom.')]:
            label=form.findChild(QLabel,name)
            label.setText(tr(text))
            label.setTextFormat(Qt.TextFormat.PlainText)
        self.path_label.setTextFormat(Qt.TextFormat.PlainText)
        callbacks={'zoomIn':lambda:self.zoom(1.25),'zoomOut':lambda:self.zoom(.8),
                   'actualSize':self.actual_size,'fitImage':self.fit,
                   'openImage':self.open_image,'openFolder':self.open_folder,
                   'changeImage':self.change_image,'closePhoto':self.close_form}
        labels={'fitImage':'Fit','openImage':'Apri immagine','openFolder':'Apri cartella',
                'changeImage':'Cambia immagine','closePhoto':'Chiudi'}
        for name,callback in callbacks.items():
            button=form.findChild(QPushButton,name)
            button.setAutoDefault(False)
            if name in labels:
                button.setText(tr(labels[name]))
            button.clicked.connect(callback)
        self.change_button=form.findChild(QPushButton,'changeImage')
        self.change_button.setToolTip(tr('Enable layer editing to change the linked photo.'))
        self.update_editable()
        layer.editingStarted.connect(self.update_editable)
        layer.editingStopped.connect(self.update_editable)
        form.widgetValueChanged.connect(self.widget_changed)
        self.load_reference(photo_reference(feature if feature is not None else form.feature(),layer))

    def invalidate(self, *args):
        self.active=False

    def update_editable(self):
        if (not self.active or sip.isdeleted(self.change_button)
                or sip.isdeleted(self.form) or sip.isdeleted(self.layer)):
            return
        current=self.form.currentFormFeature()
        index=current.fields().indexFromName(field_name(current,'photo_path'))
        self.change_button.setEnabled(self.layer.isEditable() and not self.layer.readOnly()
                                     and 0 <= index < len(current.attributes()))

    def widget_changed(self,name,value,*args):
        if not self.active:
            return
        self.update_editable()
        if name==field_name(self.layer,'photo_path'):
            self.load_reference(value)

    def load_reference(self,reference):
        if not self.active or sip.isdeleted(self.scene):
            return
        self.path,self.remote=None,None
        self.scene.clear()
        self.view.resetTransform()
        self.fitted=True
        self.has_image=False
        self.path_label.setText(reference if isinstance(reference,str) else '')
        self.form.findChild(QPushButton,'openImage').setEnabled(False)
        self.form.findChild(QPushButton,'openFolder').setEnabled(False)
        try:
            self.path,self.remote=resolve_photo(reference if isinstance(reference,str) else '',
                                                QgsProject.instance().fileName(),self.layer.source())
            self.form.findChild(QPushButton,'openImage').setEnabled(bool(self.remote) or self.path.is_file())
            self.form.findChild(QPushButton,'openFolder').setEnabled(self.path is not None and self.path.parent.is_dir())
            if self.remote:
                raise ValueError(tr('Remote image: use Open image to view it in the browser.'))
            reader=QImageReader(str(self.path))
            reader.setAutoTransform(True)
            size=reader.size()
            if not size.isValid() or size.width()*size.height()>100000000:
                raise ValueError(tr('The image is unreadable or too large for this viewer.'))
            image=reader.read()
            if image.isNull():
                raise ValueError(tr('The image could not be read.'))
            self.scene.addPixmap(QPixmap.fromImage(image))
            self.has_image=True
            self.fit()
        except (ValueError,OSError) as error:
            item=self.scene.addText(str(error))
            item.setTextWidth(max(280,self.viewport.width()-30))
            self.view.centerOn(item)
        self.scene.setSceneRect(self.scene.itemsBoundingRect())

    def eventFilter(self,watched,event):
        if self.active and watched is self.viewport and event.type()==QEvent.Type.Resize and self.fitted:
            self.fit()
        return False

    def zoom(self,factor):
        if self.active and self.has_image and .001 <= self.view.transform().m11()*factor <= 32:
            self.fitted=False
            self.view.scale(factor,factor)

    def fit(self):
        self.fitted=True
        if self.active and self.has_image:
            self.view.fitInView(self.scene.itemsBoundingRect(),Qt.AspectRatioMode.KeepAspectRatio)

    def actual_size(self):
        if not self.active:return
        self.fitted=False
        self.view.resetTransform()

    def open_image(self):
        url=QUrl(self.remote) if self.remote else QUrl.fromLocalFile(str(self.path))
        if not QDesktopServices.openUrl(url):
            QMessageBox.warning(self.form,tr('Photo viewpoint'),tr('Could not open the image.'))

    def open_folder(self):
        if self.path is not None and not QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.path.parent))):
            QMessageBox.warning(self.form,tr('Photo viewpoint'),tr('Could not open the folder.'))

    def change_image(self):
        if not self.change_button.isEnabled():
            return
        path,_=QFileDialog.getOpenFileName(self.form,tr('Select photo'),str(self.path.parent) if self.path else '',
                                         tr('Images (*.jpg *.jpeg *.tif *.tiff *.png *.webp *.bmp);;All files (*)'))
        if not path:
            return
        if not QImageReader(path).canRead():
            QMessageBox.warning(self.form,tr('Photo viewpoint'),tr('The image could not be read.'))
            return
        reference=choose_reference(self.form,path,self.layer.source())
        if reference is None:
            return
        feature=self.form.currentFormFeature()
        changes=metadata_changes(self.layer,feature,photo_metadata(self.layer,path),reference)
        for name,value in changes.items():
            if self.layer.fields().indexFromName(name)>=0:
                self.form.changeAttribute(name,value)
        self.load_reference(reference)

    def close_form(self):
        parent=self.form.parentWidget()
        while parent is not None:
            if isinstance(parent,QDialog):
                parent.close()
                return
            parent=parent.parentWidget()
        QMessageBox.information(self.form,tr('Photo viewpoint'),tr('Close the Identify panel or use its native form controls.'))
