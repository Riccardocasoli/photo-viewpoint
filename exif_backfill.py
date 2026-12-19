"""Explicit, backed-up writes through QGIS/Exiv2, never through an image encoder."""
import hashlib
import math
import os
import shutil
import tempfile
from pathlib import Path
from uuid import uuid4

from qgis.core import (QgsProject, QgsCoordinateReferenceSystem, QgsCoordinateTransform,
                       QgsDistanceArea, QgsPointXY)
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import (QDialog, QVBoxLayout, QCheckBox, QLabel,
    QDialogButtonBox, QPushButton, QPlainTextEdit, QMessageBox, QProgressDialog)
from .exif_reader import read_exif, tiff_payload, Tiff, user_comment
from .photo_paths import resolve_photo
from .schema import field_name
from .i18n import tr


def exif_tools():
    # tagImage was added in 3.30. Keep the rest of the plugin usable on 3.28.
    from qgis.core import QgsExifTools
    if not hasattr(QgsExifTools, 'tagImage'):
        raise ValueError(tr('Writing photo metadata requires QGIS 3.30 or later.'))
    return QgsExifTools


def original_comment(path):
    payload = tiff_payload(path)
    if payload is None:
        return ''
    tiff = Tiff(payload)
    main = tiff.ifd(tiff.unpack('I', 4))
    exif = tiff.ifd(main.get(0x8769, 0))
    raw = exif.get(0x9286)
    text = user_comment(raw, tiff.order)
    if raw and not text:
        raise ValueError(tr('The existing EXIF comment cannot be decoded safely.'))
    return text or ''


def fingerprint(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def viewpoint_values(layer, feature):
    geometry = feature.geometry()
    if geometry.isEmpty() or geometry.isMultipart():
        raise ValueError(tr('A single positioned viewpoint is required.'))
    if not layer.crs().isValid() or layer.crs().isGeographic():
        raise ValueError(tr('A projected viewpoint layer is required.'))
    azimuth = float(feature['azimuth'])
    if not math.isfinite(azimuth):
        raise ValueError(tr('Invalid azimuth.'))
    origin = geometry.asPoint()
    # Small ray in layer coordinates: convert grid bearing to true north.
    bearing = math.radians(azimuth % 360)
    target = QgsPointXY(origin.x() + math.sin(bearing), origin.y() + math.cos(bearing))
    tx = QgsCoordinateTransform(layer.crs(), QgsCoordinateReferenceSystem('EPSG:4326'), QgsProject.instance())
    start, end = tx.transform(origin), tx.transform(target)
    if not all(math.isfinite(v) for v in (start.x(), start.y(), end.x(), end.y())):
        raise ValueError(tr('The coordinate transformation failed.'))
    if not -90 <= start.y() <= 90 or not -180 <= start.x() <= 180:
        raise ValueError(tr('The coordinate transformation failed.'))
    area = QgsDistanceArea()
    area.setSourceCrs(QgsCoordinateReferenceSystem('EPSG:4326'), QgsProject.instance().transformContext())
    area.setEllipsoid('WGS84')
    direction = math.degrees(area.bearing(start, end)) % 360
    def text(key):
        name=field_name(feature,key)
        if feature.fields().indexFromName(name)<0:return ''
        value=feature[name]
        return value.strip() if isinstance(value,str) else ''
    return dict(latitude=start.y(), longitude=start.x(), direction=direction,
                title=text('Titolo'), description=text('descrizione'))


def prepare(layer, selected=False):
    records, skipped, paths = [], [], {}
    features = layer.getSelectedFeatures() if selected else layer.getFeatures()
    for feature in features:
        code = str(feature[field_name(feature, 'code')])
        try:
            path, remote = resolve_photo(feature[field_name(feature, 'photo_path')],
                QgsProject.instance().fileName(), layer.source())
            if remote or path is None or path.is_symlink() or not path.is_file():
                raise ValueError(tr('A local, existing image file is required.'))
            path = path.resolve()
            if path.suffix.lower() not in ('.jpg', '.jpeg', '.tif', '.tiff'):
                raise ValueError(tr('Backfill supports JPEG and TIFF images only.'))
            values = viewpoint_values(layer, feature)
            record = dict(code=code, path=path, values=values, digest=fingerprint(path))
            records.append(record)
            paths.setdefault(path, []).append(record)
        except Exception as error:
            skipped.append('%s: %s' % (code, error))
    duplicates = {path for path, rows in paths.items() if len(rows) > 1}
    for record in records:
        if record['path'] in duplicates:
            skipped.append('%s: %s' % (record['code'], tr('Multiple viewpoints reference the same image; skipped to avoid conflicting writes.')))
    return [record for record in records if record['path'] not in duplicates], skipped


def write_record(record):
    tools = exif_tools()
    path, values = record['path'], record['values']
    if path.is_symlink() or fingerprint(path) != record['digest']:
        raise ValueError(tr('The image changed after review. Review it again.'))
    # A unique backup on every run, opened exclusively; never replace a backup.
    backup = path.with_name(path.name + '.pv-backup-' + uuid4().hex + '.bak')
    with open(path, 'rb') as source, open(backup, 'xb') as destination:
        shutil.copyfileobj(source, destination)
        destination.flush()
        os.fsync(destination.fileno())
    shutil.copystat(path, backup)
    if fingerprint(backup) != record['digest']:
        raise ValueError(tr('Backup verification failed. The original was not changed.'))
    with tempfile.NamedTemporaryFile(prefix='.pv-', suffix=path.suffix, dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
    try:
        shutil.copy2(backup, temporary)
        tags = [('Exif.GPSInfo.GPSVersionID', '2 3 0 0'),
                ('Exif.GPSInfo.GPSLatitude', abs(values['latitude'])),
                ('Exif.GPSInfo.GPSLatitudeRef', 'N' if values['latitude'] >= 0 else 'S'),
                ('Exif.GPSInfo.GPSLongitude', abs(values['longitude'])),
                ('Exif.GPSInfo.GPSLongitudeRef', 'E' if values['longitude'] >= 0 else 'W'),
                ('Exif.GPSInfo.GPSMapDatum', 'WGS-84'),
                ('Exif.GPSInfo.GPSImgDirection', '%d/1000000' % round(values['direction'] * 1000000)),
                ('Exif.GPSInfo.GPSImgDirectionRef', 'T')]
        # XP text tags preserve Unicode, while XMP default-language values
        # make the text accessible to cross-platform metadata readers.
        if values['title']:
            encoded=' '.join(str(v) for v in (values['title']+'\0').encode('utf-16-le'))
            tags.extend([('Exif.Image.XPTitle',encoded),
                         ('Xmp.dc.title','lang="x-default" '+values['title'])])
        if values['description']:
            encoded=' '.join(str(v) for v in (values['description']+'\0').encode('utf-16-le'))
            tags.extend([('Exif.Image.ImageDescription',values['description']),
                         ('Exif.Image.XPComment',encoded),
                         ('Xmp.dc.description','lang="x-default" '+values['description'])])
        # Synchronize existing XMP mirrors too, so another reader sees the correction.
        existing = tools.readTags(str(temporary))
        for key in ('Xmp.exif.GPSLatitude', 'Xmp.exif.GPSLongitude',
                    'Xmp.exif.GPSImgDirection', 'Xmp.exif.GPSImgDirectionRef', 'Xmp.exif.GPSMapDatum'):
            if key not in existing:
                continue
            if key.endswith('Latitude') or key.endswith('Longitude'):
                latitude = key.endswith('Latitude')
                value = values['latitude' if latitude else 'longitude']
                ref = ('N' if value >= 0 else 'S') if latitude else ('E' if value >= 0 else 'W')
                degree = int(abs(value))
                result = '%d,%.10f%s' % (degree, (abs(value) - degree) * 60, ref)
            elif key.endswith('GPSImgDirection'):
                result = '%d/1000000' % round(values['direction'] * 1000000)
            elif key.endswith('GPSImgDirectionRef'):
                result = 'T'
            else:
                result = 'WGS-84'
            tags.append((key, result))
        for key, value in tags:
            if not tools.tagImage(str(temporary), key, value):
                raise ValueError(tr('QGIS could not write the metadata tag: ') + key)
        result = read_exif(temporary)
        for key, expected, tolerance in [('gps_lat', values['latitude'], 3e-7),
                                         ('gps_lon', values['longitude'], 3e-7)]:
            if result.get(key) is None or abs(result[key] - expected) > tolerance:
                raise ValueError(tr('Written metadata verification failed.'))
        if result.get('gps_dref') != 'T' or result.get('gps_dir') is None or abs((result['gps_dir'] - values['direction'] + 180) % 360 - 180) > 1e-5:
            raise ValueError(tr('Written metadata verification failed.'))
        for source,target in [('title','Titolo'),('description','descrizione')]:
            if values[source] and result.get(target)!=values[source]:
                raise ValueError(tr('Written text metadata verification failed. The original was not changed.'))
        for source,key in [('title','Xmp.dc.title'),('description','Xmp.dc.description')]:
            if values[source]:
                saved=tools.readTag(str(temporary),key)
                if not isinstance(saved,str) or ('lang="x-default" '+values[source]) not in saved:
                    raise ValueError(tr('Written text metadata verification failed. The original was not changed.'))
        if path.is_symlink() or fingerprint(path) != record['digest']:
            raise ValueError(tr('The image changed after review. Review it again.'))
        with open(temporary, 'rb') as stream:
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        return backup
    finally:
        if temporary.exists():
            temporary.unlink()


class BackfillDialog(QDialog):
    def __init__(self, layer, parent):
        super().__init__(parent)
        self.layer = layer
        self.records = []
        self.setWindowTitle(tr('Update photo EXIF from ViewpointLayer'))
        self.resize(760, 550)
        outer = QVBoxLayout(self)
        note = QLabel(tr('Update original JPEG/TIFF photos with current WGS84 position, true-north direction, title (Titolo) and description (descrizione). Non-empty layer text replaces the corresponding photo text; empty or missing fields preserve it. A unique backup is created beside each image. FOV, elevation, UserComment and caption are not written. Layer edits, GPS reference fields and distGPS are not changed.'), self)
        note.setWordWrap(True); outer.addWidget(note)
        self.selected = QCheckBox(tr('Selected viewpoints only'), self)
        self.selected.setEnabled(layer.selectedFeatureCount() > 0)
        self.selected.setChecked(layer.selectedFeatureCount() > 0)
        outer.addWidget(self.selected)
        self.review = QPlainTextEdit(self); self.review.setReadOnly(True); outer.addWidget(self.review)
        self.confirm = QCheckBox(tr('I confirm writing these values to the original photos, with backups.'), self)
        outer.addWidget(self.confirm)
        refresh = QPushButton(tr('Review files and values'), self)
        refresh.clicked.connect(self.refresh); outer.addWidget(refresh)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel, self)
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr('Write metadata'))
        self.buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr('Cancel'))
        self.buttons.accepted.connect(self.write); self.buttons.rejected.connect(self.reject)
        self.confirm.toggled.connect(self.enable_write)
        self.selected.toggled.connect(self.refresh)
        outer.addWidget(self.buttons)
        self.refresh()

    def enable_write(self, *args):
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(bool(self.records) and self.confirm.isChecked())

    def refresh(self, *args):
        self.confirm.setChecked(False)
        try:
            exif_tools()
            self.records, skipped = prepare(self.layer, self.selected.isChecked())
            lines = []
            for record in self.records:
                value=record['values']
                lines.append(tr('%s | %s\n  lat %.8f, lon %.8f, direction %.6f°') %
                    (record['code'],record['path'],value['latitude'],value['longitude'],value['direction']))
                lines.append(tr('Title: ')+(value['title'] or tr('(preserve existing text)')))
                lines.append(tr('Description: ')+(value['description'] or tr('(preserve existing text)')))
            self.review.setPlainText(tr('Images to update: %d') % len(self.records) + '\n\n' + '\n'.join(lines) + '\n\n' + tr('Skipped:') + '\n' + '\n'.join(skipped))
        except Exception as error:
            self.records = []
            self.review.setPlainText(str(error))
        self.enable_write()

    def write(self):
        if not self.confirm.isChecked() or not self.records:
            return
        self.buttons.setEnabled(False); self.selected.setEnabled(False); self.confirm.setEnabled(False)
        progress = QProgressDialog(tr('Writing photo metadata…'), tr('Cancel'), 0, len(self.records), self)
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(0)
        results = []
        for index, record in enumerate(self.records):
            progress.setValue(index)
            if progress.wasCanceled():
                results.append(tr('Cancelled. Completed files remain updated; remaining files were not changed.'))
                break
            try:
                backup = write_record(record)
                results.append(tr('Updated: ') + str(record['path']) + '\n' + tr('Backup: ') + str(backup))
            except Exception as error:
                results.append(tr('Failed: ') + str(record['path']) + '\n' + str(error))
        progress.setValue(len(self.records))
        self.review.setPlainText('\n\n'.join(results))
        self.records = []
        self.confirm.setEnabled(True)
        self.selected.setEnabled(self.layer.selectedFeatureCount() > 0)
        self.buttons.setEnabled(True)
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(False)
        self.confirm.setChecked(False)
