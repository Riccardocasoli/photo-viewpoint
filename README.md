# Photo viewpoint — QGIS plugin

**0.9.8 stable** — create photo viewpoints, import geotagged images, inspect
photographs and generate movable callouts in QGIS print layouts.

## New workflow

The main toolbar has three buttons: **Manage viewpoint layers**, **Edit viewpoint**
and **Photos to position**. The manager selects or creates layers, starts capture
or import (files or folders), applies styles and refreshes metadata. Folder imports
can include subfolders and always show a review before creating records.

Use QGIS **Identify Features** and open the feature form for a structured view of
attributes and the linked photograph. The native Designer form has zoom, 1:1,
fit, pan, open image/folder and staged image replacement. Enable layer editing
before changing the photo. Save native form changes and then layer edits.
The manager can configure the form for existing layers; custom forms are protected
by a replacement confirmation. Image controls require the plugin to be enabled.

Embedded EXIF, XMP and IPTC titles in JPEG/TIFF fill **Titolo**. EXIF descriptions
fill **descrizione** and an initially empty **caption**. Metadata refresh defaults
to filling empty fields; replacing values requires confirmation. New layers use
**photo_path** and **photo_filename**. Legacy `photo` remains supported. Shapefile
uses physical `photo_file` and `descrizion` with full aliases.

Hover previews show the viewpoint code and title above the image, with description
and caption below. Empty fields are hidden. Long text is abbreviated; the full
values remain available in the feature form.

## Metadata backfill and layout controls

**Manage viewpoint layers → Update photo EXIF from ViewpointLayer** reviews all or
selected records before an explicit confirmation. JPEG/TIFF position is transformed
to WGS84 and grid azimuth becomes true-north EXIF direction. Non-empty `Titolo` and
`descrizione` values replace the photo title and description; missing/empty layer
text preserves the corresponding photo text. `caption` is not used as a fallback.

Title is written to EXIF XPTitle (UTF-16LE) and the XMP dc:title default language.
Description is written to EXIF ImageDescription and XPComment plus XMP dc:description.
FOV is never written, and no synthetic FOV comment is created. Existing UserComment,
focal length, elevation, image pixels and layer captions are preserved. A unique
`.pv-backup-….bak` file is created beside each original on every run. Writes are made
to a temporary copy and verified before replacement. Duplicate references and
externally changed files are skipped. No extra software is needed; writing requires
QGIS 3.30 or later. Unsupported encodings or writing capabilities fail without
replacing the original.

Current layer geometry and attributes are used, including unsaved edits; the command
does not commit layer edits. GPS reference fields and distGPS remain unchanged until
an explicit metadata refresh. QGIS coordinate precision is approximately 0.001
arcsecond (about 3 cm). Restore an original by copying its backup over the image with
its original filename. Do not delete backups until results are checked.

In **Layout Photos**, **Choose photos for layout** stores 1/0 in `in_layout`. Missing
or NULL means included for older records. The choice applies to all layouts using
that layer. The selection table also shows title and description (empty when
missing), with full text in hover tooltips. Generate / Update removes disabled photo/caption/leader triplets, while
map symbols remain unchanged. Save frame positions first if you intend to remove and
later restore individually moved frames; save layer edits to retain the choice.
**Photo frame and leader style** controls frame/background opacity and colors, frame
width and the complete QGIS line symbol. Separate photo background from caption
background; colors include opacity. Click **Edit line…** to open the full QGIS symbol
editor. Confirming that editor now applies and persists line changes immediately.
Closing the frame dialog retains the line already confirmed. Use **Apply** for
frame/background changes. Cancel inside the line editor discards its pending changes. It applies immediately to generated items
and is saved per map/layer for future updates. Save the project to retain the style.

## Install and test

Install `prese_fotografiche_v0.9.8.zip` without extracting it using QGIS's
**Install from ZIP**. QGIS 3 and QGIS 4 are targeted; new workflows were checked
on QGIS 3.40.6 / Qt 5. The maintainer reports successful manual testing on
QGIS 3.44.19 and a QGIS 4.x installation.
See [the test checklist](QGIS4_TEST.md).

## Documentation

- [English manual](docs/manual-en.html)
- [Manuale italiano](docs/manual-it.html)
- [Separate GIF demonstrations](docs/demos/index.html)
- [Version history](CHANGELOG.md)

Open the HTML manuals in a browser. Images are embedded. The GUI follows the
QGIS locale, with an English fallback. The editable Designer template is
`forms/viewpoint.ui`; `forms/viewpoint_example.ui` shows a complete example.
A field-aware form is cached in the QGIS profile and restored on project load.

## Scope

Use a projected CRS in metres. GPS metadata is independent of editable geometry.
Static print layouts in millimetres are supported; atlas is not. Embedded titles
are read from common JPEG/TIFF EXIF/XMP/IPTC metadata. Extended XMP, sidecar .xmp,
HEIC/RAW and PNG XMP titles are not supported. The viewer limits images to 100 MP.
Original image files are never modified or uploaded.

## Credits and license

Concept and hands-on tests: Riccardo Casoli. Development, icon and documentation
assistance: ChatGPT / Codex (OpenAI). GPL-3.0-or-later, see [LICENSE](LICENSE).
Not an official QGIS/OpenAI product.

[Report an issue](https://github.com/Riccardocasoli/photo-viewpoint/issues)

## Photo path storage

When linking or importing photos, choose project-relative or absolute paths.
The saved project remembers the choice; a saved project defaults to relative,
otherwise to absolute. Relative paths require a local saved project and, on
Windows, the same drive. Web URLs are kept unchanged. Existing records are not
converted. Move the project and its photo folders together to retain relative
links; moving just the project can break them. Image replacement uses the same
choice, and folder imports choose once in the import review.
