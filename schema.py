"""English field schema and non-destructive compatibility with pre-0.6 layers."""
LEGACY = {'code': ('codice',), 'caption': ('Didascalia',),
          'photo_path': ('photo',), 'photo_filename': ('photo_file',),
          'descrizione': ('descrizion',)}
SHORT_NAMES = {'photo_filename': 'photo_file', 'descrizione': 'descrizion'}


def field_name(owner, name):
    name = 'photo_path' if name == 'photo' else name
    candidates = (name, *LEGACY.get(name, ()))
    if not hasattr(owner, 'fields'):
        return next((candidate for candidate in candidates if candidate in owner), name)
    fields = owner.fields()
    return next((candidate for candidate in candidates
                 if fields.indexFromName(candidate) >= 0), name)


def storage_field_name(layer, name):
    if layer.source().split('|')[0].lower().endswith('.shp'):
        return SHORT_NAMES.get(name, name)
    return name



def caption_length(driver=''):
    return 254 if driver=='ESRI Shapefile' else 2000


def preferred_names(names):
    first=[n for n in ('code','codice','caption','Didascalia','distGPS') if n in names]
    return first+[n for n in names if n not in first]


def configure_table(layer):
    for key,label in [('code','Code'),('caption','Caption'),('distGPS','distGPS'),
                      ('photo_path','photo_path'),('photo_filename','photo_filename'),
                      ('descrizione','descrizione')]:
        idx=layer.fields().indexFromName(field_name(layer,key))
        if idx>=0:layer.setFieldAlias(idx,label)
    from .layout_selection import configure
    configure(layer)
    config=layer.attributeTableConfig()
    config.update(layer.fields())
    columns=config.columns()
    names=[c.name for c in columns]
    rank={n:i for i,n in enumerate(preferred_names(names))}
    columns.sort(key=lambda c:rank.get(c.name,len(rank)))
    config.setColumns(columns)
    layer.setAttributeTableConfig(config)
