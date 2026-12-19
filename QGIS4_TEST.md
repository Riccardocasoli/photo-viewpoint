# Collaudo Photo viewpoint 0.9.8 — stabile

Il manutentore riferisce il completamento positivo del collaudo su QGIS 3.44.19
e su un’installazione QGIS 4.x. La checklist resta disponibile per le regressioni.

Usa una copia del progetto e dei dati. Salva le modifiche e riavvia QGIS dopo
aver installato lo ZIP interno senza estrarlo.

1. Verifica che la toolbar principale abbia soltanto tre pulsanti.
2. In Gestisci layer viewpoint scegli un layer esistente, poi crea un GeoPackage.
3. Importa una cartella senza sottocartelle e poi, su un altro layer di prova,
   con sottocartelle. Verifica l’elenco prima della conferma.
4. Prova immagini JPEG con titolo EXIF, XMP o IPTC; verifica Titolo.
5. Modifica un titolo e una caption, poi Leggi/aggiorna metadati: i valori
   devono restare con Completa solo i vuoti. Prova la sovrascrittura confermata.
6. Configura la scheda info del layer. Usa Ottieni informazioni; apri il modulo
   dal risultato o attiva l’apertura automatica per singolo risultato.
7. Controlla tutti i gruppi di campi, zoom +/−, 1:1, Adatta e pan dell’immagine.
8. In modifica cambia una foto; annulla il modulo e verifica che non sia salvata.
   Ripeti e conferma con i comandi nativi del modulo, poi salva il layer.
9. Verifica un progetto precedente con photo, uno Shapefile e un layout esistente.
10. Salva il progetto, riavvia QGIS e verifica che il modulo funzioni ancora.

Il modulo usa un hook Python dell’ambiente del plugin, non macro nel progetto.
Il plugin deve essere abilitato. Una UI personalizzata preesistente non è
sovrascritta senza conferma dal gestore. Titoli solo nei file .xmp esterni,
XMP esteso e XMP dei PNG non sono coperti da questa versione.

Regressione 0.9.8: apri la tabella attributi di un layer vuoto e di un layer
precedente con campo photo. Passa dalla vista tabella al modulo, seleziona e
deseleziona le righe. Non devono comparire KeyError e immagini di righe precedenti.

Riparazione del collegamento salvato (0.9.8): dopo il riavvio del plugin seleziona
il layer nel gestore e premi Configura scheda info viewpoint, poi salva il progetto.
Riapri progetto e tabella: la funzione deve essere importata dal modulo
prese_fotografiche.viewpoint_form, senza dipendere da alias in qgis.utils.

Percorsi 0.9.8: con un progetto salvato importa foto da file e cartella scegliendo
prima Relativo, poi Assoluto. Verifica photo_path/photo (Foto/nome.jpg oppure
percorso completo), anteprime e metadati. Prova anche inserimento manuale e
Cambia immagine. Senza progetto salvato, Relativo deve richiedere il salvataggio.
Sposta una copia del progetto insieme alla cartella Foto e verifica le immagini.

## 0.9.8 additions

- Review then cancel EXIF backfill: no changes or backup. Confirm one local JPEG/TIFF; inspect GPS, true-north direction, title/description and unique backup; verify no FOV or UserComment write. Test repeated run, missing file, shared link and cancellation.
- Compare pixel content and unrelated metadata; restore a backup manually on a disposable photo.
- Choose individual/all/no layout photos, save layer edits and reopen. Check map points remain visible.
- Apply transparent frame/background and multi-layer dashed leader; update and reopen the project. Verify settings persist and unrelated items remain unchanged.

## 0.9.8 native dialog and rendered checks

- In a print layout with generated photos, click frame color. Confirm the modal color/opacity window opens; choose an opaque red and 1 mm width.
- Choose an opaque yellow caption background independently of photo background; click Apply. Verify immediately on canvas and export, without Generate / Update.
- Click Edit line; confirm the full QGIS symbol editor opens and changes color, width, dash and symbol layers. Cancel discards changes.
- Generate / Update and reopen project: verify styles and original photo frame positions/sizes persist.
- Change caption background from the main caption controls; Generate / Update must honor the new value.

## 0.9.8 corrections

- Edit a line using the actual color, width and dash controls in QGIS; confirm with OK and inspect the layout without outer Apply.
- Close the frame dialog, update and reopen the project: confirmed line settings must remain. Cancel the native editor after changing its controls: prior settings remain.
- Verify every tagged leader changes, including duplicated/orphan leaders.
- Verify selection columns include title/description, long-text tooltips, legacy Shapefile names and empty/missing fields, without changing checkbox associations.
