"""Optional metadata columns, all names compatible with Shapefile's limit."""
from .i18n import tr
from .compat import FIELD_STRING, FIELD_DOUBLE
from qgis.core import QgsField,QgsProject,QgsCoordinateReferenceSystem,QgsCoordinateTransform,QgsPointXY,QgsDefaultValue,QgsDistanceArea
import math
from .exif_reader import read_exif
from .photo_paths import resolve_photo, photo_filename
from .schema import configure_table, field_name, storage_field_name

METADATA_FIELDS={'gps_lat':FIELD_DOUBLE,'gps_lon':FIELD_DOUBLE,'gps_alt':FIELD_DOUBLE,
 'gps_dir':FIELD_DOUBLE,'gps_x':FIELD_DOUBLE,'gps_y':FIELD_DOUBLE,
 'gps_dref':FIELD_STRING,'gps_datum':FIELD_STRING,'exif_date':FIELD_STRING,
 'exif_cam':FIELD_STRING,'exif_stat':FIELD_STRING,'descrizione':FIELD_STRING,'Titolo':FIELD_STRING}


def add_metadata_fields(layer):
    add_photo_fields(layer)
    for requested,kind in METADATA_FIELDS.items():
        name = field_name(layer, requested)
        if layer.fields().indexFromName(name) < 0:
            name = storage_field_name(layer, requested)
        idx=layer.fields().indexFromName(name)
        if idx>=0:
            if layer.fields().field(idx).type()!=kind:
                raise ValueError(tr('Metadata field has an incompatible type: ')+name)
        elif not layer.addAttribute(QgsField(name,kind,len=(254 if layer.source().split('|')[0].lower().endswith('.shp') else 2000) if requested in ('descrizione','Titolo') else 100) if kind==FIELD_STRING else QgsField(name,kind,len=24,prec=10)):
            raise ValueError(tr('Cannot add metadata field: ')+name)
    for name,kind in [('distGPS',FIELD_DOUBLE),('vp_status',FIELD_STRING)]:
        idx=layer.fields().indexFromName(name)
        if idx<0:
            if not layer.addAttribute(QgsField(name,kind,len=24,prec=3) if kind==FIELD_DOUBLE else QgsField(name,kind,len=24)):
                raise ValueError(tr('Cannot add metadata field: ')+name)
        elif layer.fields().field(idx).type()!=kind:
            raise ValueError(tr('Metadata field has an incompatible type: ')+name)
    from .layout_selection import ensure_field
    ensure_field(layer)
    configure_tracking(layer)
    configure_table(layer)
    if layer.customProperty('photo_viewpoint/form',False):
        from .viewpoint_form import configure_form
        configure_form(layer)


def add_photo_fields(layer):
    for key in ('photo_path', 'photo_filename', 'caption'):
        name = field_name(layer, key)
        if layer.fields().indexFromName(name) < 0:
            name = storage_field_name(layer, key)
            length = 254 if layer.source().split('|')[0].lower().endswith('.shp') else 2000
            if not layer.addAttribute(QgsField(name, FIELD_STRING, len=length)):
                raise ValueError(tr('Cannot add metadata field: ') + name)
        elif layer.fields().field(layer.fields().indexFromName(name)).type() != FIELD_STRING:
            raise ValueError(tr('Metadata field has an incompatible type: ') + name)


def apply_photo_values(layer, feature, metadata, reference=None):
    """Set source metadata; fill an empty caption but preserve edited captions."""
    for name, value in metadata.items():
        feature[field_name(layer, name)] = value
    if reference is not None:
        feature[field_name(layer, 'photo_path')] = reference
        feature[field_name(layer, 'photo_filename')] = photo_filename(reference)
    caption = field_name(layer, 'caption')
    old = feature[caption]
    if metadata.get('descrizione') and (not isinstance(old, str) or not old.strip()):
        feature[caption] = metadata['descrizione']


def metadata_changes(layer, feature, metadata, reference=None):
    """Return changes without overwriting an existing custom caption."""
    changes = {field_name(layer, name): value for name, value in metadata.items()}
    path = reference if reference is not None else feature[field_name(layer, 'photo_path')]
    changes[field_name(layer, 'photo_filename')] = photo_filename(path)
    if reference is not None:
        changes[field_name(layer, 'photo_path')] = reference
    caption = field_name(layer, 'caption')
    old = feature[caption]
    if metadata.get('descrizione') and (not isinstance(old, str) or not old.strip()):
        changes[caption] = metadata['descrizione']
    return changes


def configure_tracking(layer):
    if all(layer.fields().indexFromName(n)>=0 for n in ('distGPS','gps_x','gps_y')):
        expression='CASE WHEN $geometry IS NULL OR is_empty($geometry) OR "gps_x" IS NULL OR "gps_y" IS NULL THEN NULL ELSE distance($geometry, make_point("gps_x", "gps_y")) END'
        layer.setDefaultValueDefinition(layer.fields().indexFromName('distGPS'),QgsDefaultValue(expression,True))
    idx=layer.fields().indexFromName('vp_status')
    if idx>=0:
        layer.setDefaultValueDefinition(idx,QgsDefaultValue("CASE WHEN $geometry IS NULL OR is_empty($geometry) THEN 'needs_pos' ELSE 'positioned' END",True))


def grid_azimuth(layer,metadata):
    if metadata.get('gps_dref')!='T' or metadata.get('gps_dir') is None or metadata.get('gps_lat') is None or metadata.get('gps_lon') is None:
        return None
    if metadata.get('exif_stat') not in ('ok',):return None
    try:
        area=QgsDistanceArea();area.setEllipsoid('WGS84')
        origin=QgsPointXY(metadata['gps_lon'],metadata['gps_lat'])
        target=area.computeSpheroidProject(origin,100,math.radians(metadata['gps_dir']))
        tx=QgsCoordinateTransform(QgsCoordinateReferenceSystem('EPSG:4326'),layer.crs(),QgsProject.instance())
        a,b=tx.transform(origin),tx.transform(target)
        return math.degrees(math.atan2(b.x()-a.x(),b.y()-a.y()))%360
    except Exception:return None


def photo_metadata(layer,reference):
    result={name:None for name in METADATA_FIELDS}
    if not reference:
        result['exif_stat']='empty';return result
    try:
        path,remote=resolve_photo(reference,QgsProject.instance().fileName(),layer.source())
        result.update({'exif_stat':'remote'} if remote else read_exif(path))
        if result['gps_lat'] is not None and result['gps_lon'] is not None:
            datum=(result['gps_datum'] or 'WGS84').upper().replace('-','').replace(' ','')
            if datum in ('WGS84','WGS1984'):
                transform=QgsCoordinateTransform(QgsCoordinateReferenceSystem('EPSG:4326'),layer.crs(),QgsProject.instance())
                point=transform.transform(QgsPointXY(result['gps_lon'],result['gps_lat']))
                result['gps_x'],result['gps_y']=point.x(),point.y()
            else:result['exif_stat']='datum_unknown'
    except Exception:
        # Linking an image must remain possible even if its metadata is damaged.
        result['exif_stat']='unreadable'
    return result


def refresh_changes(layer, feature, metadata, overwrite=False, replace_caption=False):
    from qgis.core import QgsVariantUtils
    changes = metadata_changes(layer, feature, metadata)
    caption = field_name(layer, 'caption')
    if overwrite and replace_caption and metadata.get('descrizione'):
        changes[caption] = metadata['descrizione']
    if overwrite:
        return changes
    return {name: value for name, value in changes.items()
            if QgsVariantUtils.isNull(feature[name])
            or (isinstance(feature[name],str) and not feature[name].strip())}
