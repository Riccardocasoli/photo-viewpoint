## 0.9.8 (stable)

- Promoted to stable following maintainer-reported manual testing on QGIS 3.44.19 and QGIS 4.x.

- Apply and persist leader style as soon as the QGIS symbol editor is confirmed.
- Keep confirmed line changes when closing the frame dialog; frame/background changes still use Apply.
- Update all associated leaders independently of photo/feature pairing, including duplicated/orphan items.
- Add title and description columns, safe full-text tooltips and resizable columns to photo selection.
- Test native width, dash and color controls plus rendered line pixels, immediate acceptance and regeneration.

## 0.9.7 (experimental)

- Open explicit modal dialogs for photo-frame colors and full QGIS leader editing.
- Separate photo background and caption background, including opacity.
- Apply caption background immediately and synchronize caption controls on return.
- Refresh cached layout items and preserve background choices on Generate / Update.
- Verify actual button clicks and rendered frame/caption pixels, plus style persistence.

## 0.9.6 (experimental)

- Review and confirm writing corrected WGS84 position and true-north direction to JPEG/TIFF EXIF.
- Back up each original, verify temporary writes, and reject shared or stale image references.
- Write non-empty layer title and description to EXIF/XMP text tags; preserve existing text for empty fields.
- Exclude FOV from backfill and preserve UserComment. Rename the command to Update photo EXIF from ViewpointLayer.
- Choose individual layout photos with the persistent in_layout field (NULL/missing = included).
- Style photo frames/backgrounds and full QGIS leader symbols; preserve settings on updates.

## 0.9.5 (experimental)

- Show title above the hover image, with description and caption below.
- Hide empty fields and shorten long text to fit the map canvas.
- Preserve the viewpoint code and legacy field support.

## 0.9.4 (experimental)

- Offer project-relative or absolute paths for new photo references.
- Apply the choice once per import batch, including folder imports.
- Remember the choice in the project; validate unsaved projects and different drives.
- Preserve existing records and the form startup fixes from 0.9.3.

## 0.9.3 (experimental)

- Keep the toolbar available when a photo form cannot be restored.
- Fall back to the native attribute form when an owned form is broken.
- Preserve the importable callback and saved-hook migration from 0.9.2.

## 0.9.2 (experimental)

- Replace transient qgis.utils form aliases with an importable plugin function.
- Import the module into the embedded interpreter and clear stale initialization code.
- Migrate compatible saved layers even without GPS fields; preserve unrelated custom forms.

## 0.9.1 (experimental)

- Fix attribute-table initialization before a current feature is bound.
- Resolve image references against each feature schema, including legacy photo.
- Clear the preview when selection is empty and recreate invalidated form controllers.

## 0.9.0 (experimental)

- Three toolbar buttons with a central layer manager.
- Folder import, optionally recursive, with review before record creation.
- Read embedded EXIF/XMP/IPTC titles into Titolo.
- Fill-only or confirmed metadata replacement, with separate caption protection.
- Native Qt Designer attribute form with image preview, zoom, 1:1 and pan.

## 0.8.0 (experimental)

- Add an image preview below the unpositioned-photo list.
- Read EXIF descriptions and seed empty captions, preserving custom captions.
- Use photo_path and photo_filename in new layers; retain legacy photo support.
- Handle Shapefile's abbreviated field names with QGIS aliases.

## 0.7.8

- First stable release; no functional changes from 0.7.7.

## 0.7.7

- Qualify five legacy QGIS enum names flagged by the Qt 6 checker.

# 0.7.6 (experimental)

- Follow the QGIS interface language for plugin commands and dialogs, with an English fallback.
- Embed icons and localized screenshots in both HTML manuals.

# 0.7.5 (experimental)

- Place Layout Photos before Close in the layout menu.
- Clarify the layer creation command.
- Add original button icons, dialog screenshots and two separate animated workflow guides to the bilingual documentation.

# 0.7.4 (experimental)

- Preview local photos on hover without activating a map tool.
- Temporarily suspend the active photo layer’s native tips while the thumbnail is displayed.
- Use standard designer menu and toolbar, with a fallback in the main plugin menu.

# 0.7.3 (experimental)

- Keep the photo thumbnail visible while the pointer remains over the same viewpoint.
- Add Layout Photos to the print-layout menu and display the toolbar when supported.

# 0.7.2 (experimental)

- Preserve live photo frame positions and sizes on update, with layer fields as a fallback for missing frames.
- Refresh only the selected map and layer.
- Open Layout Photos from the print layout toolbar.

# 0.7.1 (experimental)

- Hover photo tips while the Photo preview tool is active.
- Select and order caption fields, set typography, alignment and background opacity.
- Remember caption settings per layout map and viewpoint layer.

# 0.7.0 (experimental)

- Adapt Qt bindings for QGIS 4 while retaining QGIS 3.
- Preserve field names in SQLite exports.
- Add a shared desktop smoke test runner.

# 0.6.1

Preserve case-sensitive QGIS metadata keys and use Riccardo Casoli as author.
Installable releases omit development tests and build tools; these remain in the
source repository. Optional-operation failures are logged at debug level.
No viewpoint geometry or editing behavior changes.

# Changelog

## 0.6.0 — experimental
- New English code/caption schema, table ordering and non-destructive legacy compatibility.
- Long caption capacity outside DBF limitations; English-only plugin UI.
- Apply viewpoint style dialog with four embedded/native presets and sizes.
- QML persistence and GeoPackage/SQLite default-style attempt with reported fallback.
- English-field GeoPackage copy and complete English/Italian manuals.


## 0.5.0 — experimental
- Batch image import with EXIF position and true-north-to-grid bearing conversion.
- No-GPS rows can be excluded before import or kept with NULL geometry for manual placement.
- Pending-photo dock and reversible deletion of records, never image files.
- Visible defaults (0°, 40°, 20 m), paired creation icons, distGPS and vp_status defaults.
- Source GPS attributes are not overwritten by geometric edits.


## 0.4.0 — experimental
- New unified layer creation dialog: CRS, English default name, temporary storage
  or a new GeoPackage/Shapefile/SQLite/FlatGeobuf file, project directory default.
- Bounded JPEG/TIFF EXIF reader, independent metadata fields, automatic refresh
  when linking/replacing images, and explicit refresh for existing features.
- English/Italian UI, English metadata/README and a static GitHub Pages homepage.
- Full GPL license, packaging/release validator and standard-library test workflow.
- No live GitHub repository or official QGIS approval implied.

## 0.3.0
Per-image aspect ratio, max dimensions, persisted dimX/dimY and Didascalia,
free overlap in layouts.

## 0.2.0
Layout images, point callouts, free positioning and saved page coordinates.

## 0.1.0–0.1.6
Three-click capture, labels, editable handles, image links/preview and icons.
