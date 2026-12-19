"""Create a separate dataset; never rename or delete fields in a live legacy layer."""
from .i18n import tr
from .compat import FIELD_STRING, FIELD_DOUBLE
from qgis.core import QgsVectorLayer,QgsField,QgsFeature
from .schema import field_name,preferred_names
from .create_layer_dialog import write_dataset
from .photo_metadata import configure_tracking
from .photo_paths import photo_filename


def make_english_copy(source,path):
    names=[f.name() for f in source.fields()]
    output_names=[]
    for name in names:
        target={'codice':'code','Didascalia':'caption','photo':'photo_path','photo_file':'photo_filename','descrizion':'descrizione'}.get(name,name)
        if target not in output_names:output_names.append(target)
    for name in ('caption','distGPS','photo_filename','descrizione','Titolo'):
        if name not in output_names:output_names.append(name)
    output_names=preferred_names(output_names)
    memory=QgsVectorLayer('Point',source.name()+' — English','memory');memory.setCrs(source.crs())
    fields=[]
    for name in output_names:
        old=source.fields().indexFromName(field_name(source,name))
        if name in ('caption','descrizione','photo_filename','Titolo'):field=QgsField(name,FIELD_STRING,len=2000)
        elif old>=0:field=QgsField(source.fields().field(old));field.setName(name)
        else:field=QgsField(name,FIELD_DOUBLE,len=24,prec=3)
        fields.append(field)
    if not memory.dataProvider().addAttributes(fields):raise ValueError(tr('Cannot create English schema.'))
    memory.updateFields()
    batch=[]
    for feature in source.getFeatures():
        new=QgsFeature(memory.fields());new.setGeometry(feature.geometry())
        for name in output_names:
            old=source.fields().indexFromName(field_name(source,name))
            if old>=0:new[name]=feature[old]
            elif name=='photo_filename':
                new[name]=photo_filename(feature[field_name(source, 'photo_path')])
        batch.append(new)
        if len(batch)>=500:
            if not memory.dataProvider().addFeatures(batch)[0]:raise ValueError(tr('Cannot copy records.'))
            batch=[]
    if batch and not memory.dataProvider().addFeatures(batch)[0]:raise ValueError(tr('Cannot copy records.'))
    result=write_dataset(memory,memory.name(),'GPKG',path)
    configure_tracking(result)
    return result
