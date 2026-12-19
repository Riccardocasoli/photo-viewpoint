"""Bounded title extraction from XMP and Photoshop IPTC in JPEG/TIFF files.

No XML execution, external entities, network access or writes to photographs.
"""
import html
import re
import struct
from pathlib import Path

MAX_BYTES = 8*1024*1024


def plain_text(value):
    value = re.sub(r'<!\[CDATA\[(.*?)\]\]>', lambda match: html.escape(match[1]), value, flags=re.S)
    return html.unescape(re.sub(r'<[^>]*>', '', value)).replace('\x00', '').strip() or None


def xmp_title(packet):
    text = packet.decode('utf-8-sig', 'replace')
    if '<!DOCTYPE' in text.upper() or '<!ENTITY' in text.upper():
        return None
    prefixes = re.findall(r'xmlns:([\w.-]+)\s*=\s*[\"\']http://purl.org/dc/elements/1.1/[\"\']', text)
    for prefix in prefixes or ['dc']:
        tag = re.escape(prefix) + ':title'
        match = re.search(r'<'+tag+r'\b[^>]*>(.*?)</'+tag+r'\s*>', text, re.S)
        if match:
            content = match[1]
            choices = re.findall(r'<(?:[\w.-]+:)?li\b([^>]*)>(.*?)</(?:[\w.-]+:)?li\s*>', content, re.S)
            if choices:
                choices.sort(key=lambda pair: not bool(re.search(r'xml:lang\s*=\s*[\"\']x-default[\"\']', pair[0])))
                for attrs, value in choices:
                    title = plain_text(value)
                    if title:
                        return title
            title = plain_text(content)
            if title:
                return title
        match = re.search(tag+r'\s*=\s*([\"\'])(.*?)\1', text, re.S)
        if match:
            return html.unescape(match[2]).strip() or None
    return None


def iptc_title(payload):
    """IPTC IIM ObjectName (2:5), with Headline (2:105) as fallback."""
    offset, records = 0, {}
    while offset + 5 <= len(payload):
        if payload[offset] != 0x1c:
            break
        record, dataset = payload[offset+1:offset+3]
        length = int.from_bytes(payload[offset+3:offset+5], 'big')
        offset += 5
        if length & 0x8000:
            count = length & 0x7fff
            if not 1 <= count <= 4 or offset+count > len(payload):
                break
            length = int.from_bytes(payload[offset:offset+count], 'big')
            offset += count
        if offset+length > len(payload):
            break
        records.setdefault((record, dataset), payload[offset:offset+length])
        offset += length
    utf8 = records.get((1,90)) == b'\x1b%G'
    for key in ((2,5),(2,105)):
        raw = records.get(key, b'').rstrip(b'\x00')
        if raw:
            try:
                return raw.decode('utf-8').strip() or None
            except UnicodeDecodeError:
                return raw.decode('utf-8' if utf8 else 'latin-1', 'replace').strip() or None
    return None


def photoshop_title(payload):
    if not payload.startswith(b'Photoshop 3.0\x00'):
        return None
    offset = 14
    while offset + 7 <= len(payload) and payload[offset:offset+4] == b'8BIM':
        resource = int.from_bytes(payload[offset+4:offset+6], 'big')
        offset += 6
        name_length = payload[offset]
        offset += 1 + name_length + ((name_length+1) % 2)
        if offset+4 > len(payload):
            return None
        length = int.from_bytes(payload[offset:offset+4], 'big')
        offset += 4
        if offset+length > len(payload):
            return None
        if resource == 0x0404:
            title = iptc_title(payload[offset:offset+length])
            if title:
                return title
        offset += length + length%2
    return None


def jpeg_title(path):
    xmp, iptc = None, None
    with Path(path).open('rb') as stream:
        if stream.read(2) != b'\xff\xd8':
            return None
        scanned = 2
        while scanned < MAX_BYTES:
            marker = stream.read(1)
            scanned += 1
            if marker != b'\xff':
                break
            while marker == b'\xff' and scanned < MAX_BYTES:
                marker = stream.read(1)
                scanned += 1
            if not marker or marker in (b'\xda',b'\xd9'):
                break
            if marker == b'\x01' or 0xd0 <= marker[0] <= 0xd7:
                continue
            size = stream.read(2)
            if len(size)!=2:
                break
            length = struct.unpack('>H',size)[0]-2
            if length<0 or scanned+length+2 > MAX_BYTES:
                break
            payload = stream.read(length)
            scanned += length+2
            if len(payload)!=length:
                break
            prefix = b'http://ns.adobe.com/xap/1.0/\x00'
            if marker == b'\xe1' and payload.startswith(prefix):
                xmp = xmp or xmp_title(payload[len(prefix):])
            elif marker == b'\xed':
                iptc = iptc or photoshop_title(payload)
    return xmp or iptc
