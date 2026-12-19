"""Resolve photo references without accessing or downloading their contents."""
from .i18n import tr
from pathlib import Path
from urllib.parse import urlparse, unquote


def resolve_photo(reference, project_file='', layer_source=''):
    reference = reference.strip()
    if not reference:
        raise ValueError(tr('Questa presa non ha un riferimento nel campo photo.'))
    parsed = urlparse(reference)
    if parsed.scheme.lower() in ('http', 'https'):
        return None, reference
    if parsed.scheme.lower() == 'file':
        if parsed.netloc and parsed.netloc.lower() != 'localhost':
            reference = '//' + parsed.netloc + unquote(parsed.path)
        else:
            reference = unquote(parsed.path)
            if len(reference) > 2 and reference[0] == '/' and reference[2] == ':':
                reference = reference[1:]
    elif parsed.scheme and not (len(parsed.scheme) == 1 and len(reference) > 1 and reference[1] == ':'):
        raise ValueError(tr('Usa un percorso locale, un URL file:// o un URL https://.'))
    path = Path(reference).expanduser()
    if not path.is_absolute():
        if project_file:
            base = Path(project_file).parent
        else:
            source = layer_source.split('|', 1)[0]
            if not source or not Path(source).is_absolute():
                raise ValueError(tr('Per un percorso relativo salva prima il progetto oppure usa un percorso assoluto.'))
            base = Path(source).parent
        path = base / path
    return path, None


def photo_filename(reference):
    """Filename only, including URLs and Windows paths on other platforms."""
    if not isinstance(reference, str) or not reference.strip():
        return ''
    reference = reference.strip()
    parsed = urlparse(reference)
    path = unquote(parsed.path) if parsed.scheme.lower() in ('file', 'http', 'https') else reference
    return path.replace('\\', '/').rsplit('/', 1)[-1]


def storage_reference(reference, mode, project_file='', layer_source=''):
    """Convert a new link without changing the existing file or other records."""
    import os
    if mode not in ('absolute', 'relative'):
        raise ValueError('Unknown photo path mode.')
    if not isinstance(reference, str) or not reference.strip():
        return ''
    # Web links are not local paths and must remain URLs in either mode.
    if urlparse(reference.strip()).scheme.lower() in ('http', 'https'):
        return reference.strip()
    if mode == 'relative' and (not project_file or '://' in project_file):
        raise ValueError(tr('Save the QGIS project to a local file before storing relative photo paths.'))
    path, remote = resolve_photo(reference, project_file, layer_source)
    if remote:
        return remote
    # A pasted Windows path is not a relative path on macOS/Linux.
    text = str(path)
    original = reference.strip()
    if os.name != 'nt' and len(original) >= 3 and original[0].isalpha() and original[1] == ':' and original[2] in ('/', '\\'):
        raise ValueError(tr('This is a Windows path. Choose the image from its location on this computer.'))
    absolute = os.path.abspath(text)
    if mode == 'absolute':
        return str(Path(absolute))
    try:
        relative = os.path.relpath(absolute, str(Path(project_file).parent))
    except ValueError as error:
        raise ValueError(tr('The photo and project must be on the same drive to store a relative path.')) from error
    return Path(relative).as_posix()
