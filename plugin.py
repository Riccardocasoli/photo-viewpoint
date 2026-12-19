import logging
from .schema import field_name
from .schema import configure_table, caption_length
from .i18n import tr
import math
from pathlib import Path
from .compat import FIELD_STRING, FIELD_DOUBLE
from .compat import WKB_POINT
from .compat import GEOMETRY_LINE
from .compat import DISTANCE_METRES
from .compat import mouse_position
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor, QIcon, QKeySequence
from .compat import QAction
from qgis.PyQt.QtWidgets import QDialog, QFileDialog, QMessageBox, QInputDialog
from qgis.core import (
    Qgis, QgsProject, QgsVectorLayer, QgsField, QgsFeature, QgsGeometry,
    QgsPointXY, QgsMarkerSymbol, QgsLineSymbol,
    QgsGeometryGeneratorSymbolLayer, QgsSingleSymbolRenderer,
    QgsPalLayerSettings, QgsTextFormat, QgsTextBufferSettings,
    QgsVectorLayerSimpleLabeling, QgsFeatureRequest, QgsRectangle, QgsVectorFileWriter,
)
from qgis.gui import QgsMapTool, QgsRubberBand, QgsVertexMarker, QgsProjectionSelectionDialog
from .geometry_utils import direction, aperture, endpoint, valid_fov
from .photo_dialog import PhotoDialog
from .photo_preview import PreviewTool, PhotoHover
from .create_layer_dialog import CreateLayerDialog, create_layer_title, write_dataset
from .photo_metadata import METADATA_FIELDS, add_metadata_fields, photo_metadata, configure_tracking, apply_photo_values, metadata_changes, refresh_changes
from .import_utils import gps_distance


FIELDS = {'code': FIELD_STRING, 'azimuth': FIELD_DOUBLE,
          'fov': FIELD_DOUBLE, 'distance': FIELD_DOUBLE,
          'photo_path': FIELD_STRING, 'note': FIELD_STRING}
EXPRESSION = '''collect_geometries(
 make_line($geometry, project($geometry, "distance", radians("azimuth"-"fov"/2.0))),
 make_line($geometry, project($geometry, "distance", radians("azimuth"+"fov"/2.0))))'''


class PhotoPlugin:
    def __init__(self, iface):
        self.iface = iface
        self.canvas = iface.mapCanvas()
        self.tool = None
        self.actions = []
        self.layout_toolbars = {}
        self.pending_dock = None

    def initGui(self):
        self.toolbar = self.iface.addToolBar(tr('Prese fotografiche'))
        self.toolbar.setObjectName('PreseFotograficheToolbar')
        self.toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        for text, icon, callback in [
            (tr('Manage viewpoint layers'), 'layer.svg', self.manage_layers),
            (tr('Modifica presa'), 'edit.svg', lambda: self.activate(True)),
            (tr('Photos to position'), 'pending.svg', self.show_pending),
        ]:
            action = QAction(QIcon(str(Path(__file__).parent / 'icons' / icon)), text, self.iface.mainWindow())
            action.setToolTip(text)
            action.setStatusTip(text)
            action.triggered.connect(callback)
            self.toolbar.addAction(action)
            self.iface.addPluginToMenu(tr('Prese fotografiche'), action)
            self.actions.append(action)
        QgsProject.instance().readProject.connect(self.restore_layout_links)
        self.restore_layout_links()
        self.photo_hover = PhotoHover(self)
        self.iface.currentLayerChanged.connect(self.photo_hover.clear_tip)
        fallback = QAction(tr('Layout Photos…'), self.iface.mainWindow())
        fallback.triggered.connect(self.open_layout_photos)
        self.iface.addPluginToMenu(tr('Prese fotografiche'), fallback)
        self.actions.append(fallback)
        self.iface.layoutDesignerOpened.connect(self.add_layout_toolbar)
        self.iface.layoutDesignerWillBeClosed.connect(self.remove_layout_toolbar)
        for designer in self.iface.openLayoutDesigners():
            self.add_layout_toolbar(designer)

    def unload(self):
        self.stop()
        self.iface.currentLayerChanged.disconnect(self.photo_hover.clear_tip)
        self.photo_hover.dispose()
        self.iface.layoutDesignerOpened.disconnect(self.add_layout_toolbar)
        self.iface.layoutDesignerWillBeClosed.disconnect(self.remove_layout_toolbar)
        for designer in list(self.layout_toolbars):
            self.remove_layout_toolbar(designer)
        if self.pending_dock is not None:
            self.iface.removeDockWidget(self.pending_dock)
            self.pending_dock.deleteLater()
            self.pending_dock=None
        QgsProject.instance().readProject.disconnect(self.restore_layout_links)
        for action in self.actions:
            self.iface.removePluginMenu(tr('Prese fotografiche'), action)
        self.toolbar.deleteLater()

    def add_layout_toolbar(self, designer):
        if designer in self.layout_toolbars:
            return
        # Use the designer API directly: designer.layout() can be exposed
        # as a base QgsLayout wrapper, even for an ordinary print layout.
        menu, toolbar = designer.layoutMenu(), designer.layoutToolbar()
        if menu is None and toolbar is None:
            return
        action = QAction(QIcon(str(Path(__file__).parent / 'icons' / 'layout.svg')),
                         tr('Layout Photos'), designer.window())
        action.triggered.connect(lambda checked=False: self.layout_photos(designer))
        if menu is not None:
            close_keys = QKeySequence.keyBindings(QKeySequence.StandardKey.Close)
            close_action = next((entry for entry in menu.actions()
                                 if 'close' in entry.objectName().lower()
                                 or any(key in close_keys for key in entry.shortcuts())
                                 or entry.text().replace('&', '').strip().casefold() in ('close', 'chiudi')), None)
            if close_action is not None:
                menu.insertAction(close_action, action)
            else:
                menu.addAction(action)
        if toolbar is not None:
            toolbar.addAction(action)
        self.layout_toolbars[designer] = (menu, action, toolbar)

    def remove_layout_toolbar(self, designer):
        entry = self.layout_toolbars.pop(designer, None)
        if entry is not None:
            menu, action, toolbar = entry
            for container in (menu, toolbar):
                if container is not None:
                    container.removeAction(action)
            action.deleteLater()

    def open_layout_photos(self):
        layouts = QgsProject.instance().layoutManager().printLayouts()
        if not layouts:
            self.message(tr('Create a print layout first.'), True)
            return
        names = [layout.name() for layout in layouts]
        name, accepted = (names[0], True) if len(names) == 1 else QInputDialog.getItem(
            self.iface.mainWindow(), tr('Layout Photos'), tr('Print layout:'), names, 0, False)
        if accepted:
            designer = self.iface.openLayoutDesigner(layouts[names.index(name)])
            if designer is not None:
                self.layout_photos(designer)

    def layout_photos(self, designer):
        from .layout_photos import LayoutPhotosDialog
        layout = designer.masterLayout()
        from qgis.core import QgsPrintLayout
        if not isinstance(layout, QgsPrintLayout):
            layout = designer.layout()
        if layout is not None and hasattr(layout, 'atlas') and hasattr(layout, 'name'):
            LayoutPhotosDialog(self, layout, designer.window()).exec()
        else:
            self.message(tr('Layout Photos requires a print layout.'), True)

    def restore_layout_links(self, *args):
        from .layout_photos import restore_links, compatible
        try:
            restore_links()
        except Exception:
            logging.getLogger(__name__).exception('Could not restore photo layout links')
            self.message(tr('Some photo layout links could not be restored. Regenerate them from Layout Photos.'),True)
        for layer in QgsProject.instance().mapLayers().values():
            if not compatible(layer):
                continue
            try:
                configure_tracking(layer)
                configure_table(layer)
                from .viewpoint_form import configure_form
                configure_form(layer)
            except Exception:
                logging.getLogger(__name__).exception('Could not restore the viewpoint form')
                try:
                    from .viewpoint_form import fallback_form
                    fallback_form(layer)
                except Exception:
                    logging.getLogger(__name__).exception('Could not restore the basic attribute form')
                self.message(tr('The photo form could not be restored. The plugin remains available; use Manage viewpoint layers to configure the form again.'),True)

    def show_pending(self):
        try:
            layer=self.layer()
            if self.pending_dock is None:
                from .import_photos import PendingPhotosDock
                self.pending_dock=PendingPhotosDock(self)
                self.iface.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea,self.pending_dock)
            self.pending_dock.bind(layer)
        except ValueError as error:self.message(str(error),True)

    def manage_layers(self):
        from .layer_manager import LayerManager
        LayerManager(self).exec()

    def import_folder(self):
        from .layer_manager import FolderImportDialog
        dialog=FolderImportDialog(self.iface.mainWindow())
        if dialog.exec()==QDialog.DialogCode.Accepted:
            self.import_photos(dialog.paths)

    def import_photos(self, paths=None):
        try:
            layer=self.layer()
            self.stop()
            if paths is None:
                paths,_=QFileDialog.getOpenFileNames(self.iface.mainWindow(),tr('Select photos to import'),QgsProject.instance().homePath(),
                    tr('Images (*.jpg *.jpeg *.JPG *.JPEG *.tif *.tiff *.TIF *.TIFF *.png *.PNG);;All files (*)'))
            if not paths:return
            from .import_photos import ImportPhotosDialog,import_records
            dialog=ImportPhotosDialog(self,layer,list(dict.fromkeys(paths)))
            if dialog.exec()!=QDialog.DialogCode.Accepted:return
            records,defaults=dialog.values()
            if not records:return
            count,pending=import_records(layer,records,defaults)
            self.message(tr('%d records created; %d need a manual position. Save layer edits.')%(count,pending))
            if pending:self.show_pending()
        except Exception as error:self.message(str(error),True)

    def message(self, text, warning=False):
        self.iface.messageBar().pushMessage(tr('Prese fotografiche'), text,
            level=Qgis.MessageLevel.Warning if warning else Qgis.MessageLevel.Info, duration=6)

    def stop(self):
        if self.tool:
            self.canvas.unsetMapTool(self.tool)
            self.tool.dispose()
            self.tool = None

    def layer(self):
        layer = self.iface.activeLayer()
        if not isinstance(layer, QgsVectorLayer) or layer.wkbType() != WKB_POINT:
            raise ValueError(tr('Seleziona un layer Point semplice (senza Z/M).'))
        crs = layer.crs()
        if not crs.isValid() or crs.isGeographic() or crs.mapUnits() != DISTANCE_METRES:
            raise ValueError(tr('Il layer deve avere un CRS proiettato con unità in metri.'))
        missing = [name for name in FIELDS if layer.fields().indexFromName(field_name(layer,name)) < 0]
        if missing:
            raise ValueError(tr('Campi mancanti: ') + ', '.join(missing) + tr('. Usa Crea layer foto.'))
        if layer.fields().field(field_name(layer,'code')).type() != FIELD_STRING:
            raise ValueError(tr('Il campo codice deve essere di tipo Testo.'))
        for name in ('azimuth', 'fov', 'distance'):
            if layer.fields().field(name).type() != FIELD_DOUBLE:
                raise ValueError(tr('Il campo ') + name + tr(' deve essere di tipo Decimale/Double.'))
        return layer

    def create_layer(self, parent=None):
        dialog = CreateLayerDialog(parent or self.iface.mainWindow())
        if dialog.exec()!=QDialog.DialogCode.Accepted:
            return
        name,crs,driver,path=dialog.values()
        layer = QgsVectorLayer('Point', name, 'memory')
        layer.setCrs(crs)
        from .compat import FIELD_INT
        all_fields={'in_layout':FIELD_INT,'code':FIELD_STRING,'caption':FIELD_STRING,'distGPS':FIELD_DOUBLE,'photo_filename':FIELD_STRING,
            **{n:k for n,k in FIELDS.items() if n!='code'},**METADATA_FIELDS,'vp_status':FIELD_STRING}
        fields=[]
        for field_name,kind in all_fields.items():
            length=caption_length(driver) if field_name in ('caption','descrizione','Titolo','photo_path','photo_filename') else 254
            fields.append(QgsField(field_name,kind,len=length) if kind==FIELD_STRING else QgsField(field_name,kind,len=1) if kind==FIELD_INT else QgsField(field_name,kind,len=24,prec=10))
        if not layer.dataProvider().addAttributes(fields):
            self.message(tr('Cannot create layer fields.'),True);return
        layer.updateFields()
        if driver!='memory':
            try:
                layer=write_dataset(layer,name,driver,path)
            except Exception as error:
                self.message(str(error),True);return
        self.stop()
        configure_tracking(layer)
        self.style(layer)
        QgsProject.instance().addMapLayer(layer)
        self.iface.setActiveLayer(layer)
        from .viewpoint_form import configure_form
        configure_form(layer)
        status=tr('Temporary layer created. Export its data before closing QGIS.') if driver=='memory' else tr('File layer created. Save the project to preserve its style; save edits as usual.')
        if driver!='memory':
            try:
                from .viewpoint_styles import save_portable_style
                self.message(status+' | '+' | '.join(save_portable_style(layer)))
            except Exception as error:self.message(status+tr(' Style save failed: ')+str(error),True)
        else:self.message(status)

    def style(self, layer):
        from .viewpoint_styles import apply_style
        apply_style(layer,'classic',2.5,True)

    def apply_style(self, parent=None):
        try:
            layer=self.layer()
            from .viewpoint_styles import StyleDialog,apply_style,save_portable_style
            dialog=StyleDialog(parent or self.iface.mainWindow(),layer,lambda:self.english_copy(layer))
            if dialog.exec()!=QDialog.DialogCode.Accepted:return
            apply_style(layer,dialog.preset.currentData(),dialog.size.value(),dialog.labels.isChecked())
            if dialog.persist.isChecked():self.message(' | '.join(save_portable_style(layer)))
        except Exception as error:
            self.message(str(error), True)

    def english_copy(self,layer):
        filename,_=QFileDialog.getSaveFileName(self.iface.mainWindow(),tr('Create English-field GeoPackage copy'),QgsProject.instance().homePath(),'GeoPackage (*.gpkg)')
        if not filename:return
        if not filename.lower().endswith('.gpkg'):filename+='.gpkg'
        try:
            from .english_copy import make_english_copy
            from .viewpoint_styles import apply_style,save_portable_style
            copy=make_english_copy(layer,filename)
            apply_style(copy,layer.customProperty('photo_viewpoint/preset','classic'),float(layer.customProperty('photo_viewpoint/size',4)),layer.labelsEnabled())
            QgsProject.instance().addMapLayer(copy)
            save_portable_style(copy)
            QMessageBox.information(self.iface.mainWindow(),tr('English-field copy'),tr('Copy created. The original layer is unchanged. Select the copy to use it; regenerate layout photo links for the new layer.'))
        except Exception as error:self.message(str(error),True)

    def activate(self, editing):
        try:
            layer = self.layer()
            if layer.readOnly() or (not layer.isEditable() and not layer.startEditing()):
                raise ValueError(tr('Impossibile attivare la modifica del layer.'))
            self.stop()
            self.tool = PhotoTool(self, layer, editing)
            self.canvas.setMapTool(self.tool)
            self.tool.hint()
        except ValueError as error:
            self.message(str(error), True)

    def activate_preview(self):
        try:
            layer = self.layer()
            self.stop()
            self.tool = PreviewTool(self, layer)
            self.canvas.setMapTool(self.tool)
            self.iface.statusBarIface().showMessage(tr('Hover over a viewpoint for a thumbnail; click to open the photo.'))
        except ValueError as error:
            self.message(str(error), True)

    def ask_details(self, layer):
        used = {str(f[field_name(f, 'code')]) for f in layer.getFeatures() if f[field_name(f, 'code')] is not None}
        n = 1
        while 'F%03d' % n in used:
            n += 1
        dialog = PhotoDialog(self.iface.mainWindow(), 'F%03d' % n, used, layer.source())
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return None
        return dialog.values()

    def change_photo(self, layer, fid, reference):
        if not layer.getFeature(fid).isValid():
            raise ValueError(tr('La presa non esiste più nel layer.'))
        if layer.readOnly() or (not layer.isEditable() and not layer.startEditing()):
            raise ValueError(tr('Impossibile attivare la modifica del layer.'))
        index = layer.fields().indexFromName(field_name(layer, 'photo_path'))
        if index < 0:
            raise ValueError(tr('Il campo photo non è presente nel layer.'))
        metadata=photo_metadata(layer,reference)
        layer.beginEditCommand(tr('Cambia immagine della presa'))
        try:
            add_metadata_fields(layer)
            for name,value in metadata_changes(layer, layer.getFeature(fid), metadata, reference).items():
                if not layer.changeAttributeValue(fid,layer.fields().indexFromName(name),value):
                    raise ValueError(tr('Image reference or metadata update failed.'))
            layer.endEditCommand()
        except Exception:
            layer.destroyEditCommand()
            raise
        layer.triggerRepaint()

    def read_metadata(self):
        try:
            layer=self.layer()
            from .layer_manager import MetadataOptions
            options=MetadataOptions(self.iface.mainWindow(),layer.selectedFeatureCount())
            if options.exec()!=QDialog.DialogCode.Accepted:return
            if layer.readOnly() or (not layer.isEditable() and not layer.startEditing()):
                raise ValueError(tr('The layer cannot be edited.'))
            features=list(layer.getSelectedFeatures() if options.selected.isChecked() else layer.getFeatures())
            layer.beginEditCommand(tr('Read photo metadata'))
            try:
                add_metadata_fields(layer)
                for feature in features:
                    reference=feature[field_name(feature, 'photo_path')] if isinstance(feature[field_name(feature, 'photo_path')],str) else ''
                    for name,value in refresh_changes(layer, layer.getFeature(feature.id()), photo_metadata(layer,reference), options.replace.isChecked(), options.replace.isChecked() and options.captions.isChecked()).items():
                        if not layer.changeAttributeValue(feature.id(),layer.fields().indexFromName(name),value):
                            raise ValueError(tr('Metadata update failed.'))
                layer.endEditCommand()
            except Exception:
                layer.destroyEditCommand();raise
            self.message(tr('Metadata processed for %d photo(s). Check exif_stat and save layer edits.') % len(features))
        except Exception as error:
            self.message(str(error),True)


class PhotoTool(QgsMapTool):
    def __init__(self, plugin, layer, editing):
        super().__init__(plugin.canvas)
        self.plugin, self.layer, self.editing = plugin, layer, editing
        self.state = None
        self.stage = 0
        self.fid = None
        self.drag = None
        self.backup = None
        self.markers = []
        self.rubber = QgsRubberBand(self.canvas(), GEOMETRY_LINE)
        self.rubber.setColor(QColor(35, 125, 210))
        self.rubber.setWidth(2)
        self.setCursor(Qt.CursorShape.CrossCursor)
        layer.willBeDeleted.connect(self.layer_deleted)
        layer.editingStopped.connect(self.editing_stopped)
        self.canvas().destinationCrsChanged.connect(self.refresh)

    def layer_deleted(self):
        self.plugin.stop()

    def editing_stopped(self):
        self.plugin.stop()

    def refresh(self):
        if self.state:
            self.draw()

    def hint(self):
        if self.editing:
            text = tr('Clic sul punto; trascina posizione, asse o bordo. Esc annulla il trascinamento.')
        else:
            text = [tr('1/3: punto di presa'), tr('2/3: direzione e lunghezza'),
                    tr('3/3: bordo del campo visivo; poi assegna il codice')][self.stage]
        self.plugin.iface.statusBarIface().showMessage(text)

    def point(self, event):
        p = self.toLayerCoordinates(self.layer, event.mapPoint())
        return p.x(), p.y()

    def map_point(self, p):
        return self.toMapCoordinates(self.layer, QgsPointXY(*p))

    def screen_distance(self, event, p):
        pixel = self.toCanvasCoordinates(self.map_point(p))
        return math.hypot(pixel.x() - mouse_position(event).x(), pixel.y() - mouse_position(event).y())

    def handles(self):
        s = self.state
        return [s['origin'], endpoint(s['origin'], s['azimuth'], s['distance']),
                endpoint(s['origin'], s['azimuth'] + s['fov']/2, s['distance'])]

    def clear_markers(self):
        for marker in self.markers:
            self.canvas().scene().removeItem(marker)
        self.markers = []

    def draw(self):
        self.clear_markers()
        self.rubber.reset(GEOMETRY_LINE)
        if not self.state:
            return
        s = self.state
        center = QgsPointXY(*s['origin'])
        angles = [s['azimuth']] if self.stage == 1 and not self.editing else [
            s['azimuth']-s['fov']/2, s['azimuth'], s['azimuth']+s['fov']/2]
        lines = [[center, QgsPointXY(*endpoint(s['origin'], angle, s['distance']))] for angle in angles]
        self.rubber.setToGeometry(QgsGeometry.fromMultiPolylineXY(lines), self.layer)
        points = self.handles() if self.editing else [s['origin']]
        for i, p in enumerate(points):
            marker = QgsVertexMarker(self.canvas())
            marker.setCenter(self.map_point(p))
            marker.setIconType(QgsVertexMarker.IconType.ICON_BOX if i else QgsVertexMarker.IconType.ICON_CIRCLE)
            marker.setIconSize(10)
            marker.setColor(QColor('blue'))
            marker.setPenWidth(2)
            self.markers.append(marker)
        self.plugin.iface.statusBarIface().showMessage(
            tr('Azimut %.1f° | Apertura %.1f° | Lunghezza %.2f m%s') % (
                s['azimuth'], s['fov'], s['distance'],
                '' if valid_fov(s['fov']) else tr(' | Apertura ammessa: 1–179°')))

    def reset(self):
        self.state, self.fid, self.drag, self.backup = None, None, None, None
        self.stage = 0
        self.draw()
        self.hint()

    def canvasPressEvent(self, event):
        if not self.editing or event.button() != Qt.MouseButton.LeftButton:
            return
        if self.state:
            distances = [self.screen_distance(event, p) for p in self.handles()]
            index = min(range(3), key=lambda i: distances[i])
            if distances[index] <= 12:
                self.drag = index
                self.backup = dict(self.state)
                return
        self.pick(event)

    def pick(self, event):
        # Filter in layer coordinates, then choose within 12 screen pixels.
        pos = mouse_position(event)
        transform = self.canvas().getCoordinateTransform()
        corners = [self.toLayerCoordinates(self.layer, transform.toMapCoordinates(x, y))
                   for x, y in [(pos.x()-12, pos.y()-12), (pos.x()+12, pos.y()-12),
                                (pos.x()-12, pos.y()+12), (pos.x()+12, pos.y()+12)]]
        rect = QgsRectangle(min(p.x() for p in corners), min(p.y() for p in corners),
                            max(p.x() for p in corners), max(p.y() for p in corners))
        candidates = []
        for feature in self.layer.getFeatures(QgsFeatureRequest().setFilterRect(rect)):
            if feature.geometry().isEmpty():
                continue
            p = feature.geometry().asPoint()
            d = self.screen_distance(event, (p.x(), p.y()))
            if d <= 12:
                candidates.append((d, feature))
        if not candidates:
            self.layer.removeSelection()
            self.reset()
            return
        feature = min(candidates, key=lambda item: item[0])[1]
        try:
            az, fov, length = [float(feature[name]) for name in ('azimuth', 'fov', 'distance')]
            if not all(math.isfinite(v) for v in (az, fov, length)) or length <= 0 or not valid_fov(fov):
                raise ValueError()
        except (TypeError, ValueError):
            self.plugin.message(tr('La feature ha parametri mancanti o non validi.'), True)
            return
        p = feature.geometry().asPoint()
        self.fid = feature.id()
        self.state = {'origin': (p.x(), p.y()), 'azimuth': az % 360, 'fov': fov, 'distance': length}
        self.layer.selectByIds([self.fid])
        self.draw()

    def canvasMoveEvent(self, event):
        if not self.state or (self.editing and self.drag is None):
            return
        try:
            p = self.point(event)
            s = self.state
            if self.editing and self.drag == 0:
                s['origin'] = p
            elif (not self.editing and self.stage == 1) or self.drag == 1:
                s['azimuth'], s['distance'] = direction(s['origin'], p)
            else:
                edge, _ = direction(s['origin'], p)
                s['fov'] = aperture(s['azimuth'], edge)
            self.draw()
        except ValueError:
            logging.getLogger(__name__).debug('Optional operation could not complete', exc_info=True)

    def canvasReleaseEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return
        if self.editing:
            if self.drag is not None:
                self.canvasMoveEvent(event)
                if valid_fov(self.state['fov']):
                    self.save_edit()
                else:
                    self.state = self.backup
                    self.plugin.message(tr('Apertura ammessa: 1–179°. Modifica annullata.'), True)
                self.drag, self.backup = None, None
                self.draw()
            return
        try:
            p = self.point(event)
            if self.stage == 0:
                self.state = {'origin': p, 'azimuth': 0.0, 'distance': 1.0, 'fov': 60.0}
                self.stage = 1
            elif self.stage == 1:
                self.state['azimuth'], self.state['distance'] = direction(self.state['origin'], p)
                self.stage = 2
            else:
                edge, _ = direction(self.state['origin'], p)
                self.state['fov'] = aperture(self.state['azimuth'], edge)
                if not valid_fov(self.state['fov']):
                    raise ValueError(tr('Apertura ammessa: 1–179°. Scegli un bordo davanti alla presa.'))
                details = self.plugin.ask_details(self.layer)
                if details is None:
                    self.reset()
                    return
                self.save_new(*details)
                self.reset()
                return
            self.draw()
            self.hint()
        except ValueError as error:
            self.plugin.message(str(error), True)

    def save_new(self, code, photo=''):
        metadata=photo_metadata(self.layer,photo)
        self.layer.beginEditCommand(tr('Nuova presa fotografica ') + code)
        try:
            add_metadata_fields(self.layer)
            self._insert_feature(code,photo,metadata)
            self.layer.endEditCommand()
        except Exception:
            self.layer.destroyEditCommand()
            raise
        self.layer.triggerRepaint()

    def _insert_feature(self,code,photo,metadata):
        feature = QgsFeature(self.layer.fields())
        feature.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(*self.state['origin'])))
        for name in ('azimuth', 'fov', 'distance'):
            feature[name] = self.state[name]
        feature[field_name(feature, 'code')] = code
        apply_photo_values(self.layer, feature, metadata, photo)
        feature['distGPS']=gps_distance(self.state['origin'],metadata)
        feature['in_layout']=1
        feature['vp_status']='positioned'
        if not self.layer.addFeature(feature):
            raise ValueError(tr('Inserimento fallito. Nessuna presa aggiunta.'))

    def save_edit(self):
        # The feature may have been deleted or changed in an attribute table.
        if not self.layer.getFeature(self.fid).isValid():
            self.plugin.message(tr('La feature è stata rimossa.'), True)
            self.state = self.backup
            return
        self.layer.beginEditCommand(tr('Modifica presa fotografica'))
        success = self.layer.changeGeometry(self.fid, QgsGeometry.fromPointXY(QgsPointXY(*self.state['origin'])))
        for name in ('azimuth', 'fov', 'distance'):
            success = self.layer.changeAttributeValue(self.fid, self.layer.fields().indexFromName(name), self.state[name]) and success
        if success:
            self.layer.endEditCommand()
        else:
            self.layer.destroyEditCommand()
            self.state = self.backup
            self.plugin.message(tr('Modifica fallita e annullata.'), True)
        self.layer.triggerRepaint()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            if self.drag is not None:
                self.state = self.backup
                self.drag, self.backup = None, None
                self.draw()
            else:
                self.reset()
        elif event.key() == Qt.Key.Key_Backspace and not self.editing and self.stage:
            self.stage -= 1
            if self.stage == 0:
                self.reset()
            else:
                self.draw()
                self.hint()

    def deactivate(self):
        self.reset()
        self.plugin.iface.statusBarIface().clearMessage()
        super().deactivate()

    def dispose(self):
        self.clear_markers()
        self.canvas().scene().removeItem(self.rubber)
        for signal, slot in [(self.layer.willBeDeleted, self.layer_deleted),
                             (self.layer.editingStopped, self.editing_stopped),
                             (self.canvas().destinationCrsChanged, self.refresh)]:
            try:
                signal.disconnect(slot)
            except (TypeError, RuntimeError):
                logging.getLogger(__name__).debug('Optional operation could not complete', exc_info=True)
