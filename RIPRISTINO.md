# Ripristino 0.9.8

1. Salva il lavoro e apri un progetto nuovo vuoto.
2. Installa lo ZIP 0.9.8 senza estrarlo e riavvia QGIS.
3. Verifica che Photo viewpoint sia abilitato nel gestore plugin.
4. Apri il progetto e seleziona il layer nel gestore del plugin.
5. Premi Configura scheda info viewpoint e salva il progetto.

Se la barra è nascosta, cercala in Visualizza → Barre degli strumenti.
La 0.9.8 include le correzioni della 0.9.2 e una protezione contro errori del
modulo all’avvio. Se il modulo fotografico non si carica, il plugin resta
accessibile e prova a ripristinare la normale tabella attributi. Non vengono
eliminati layer, record o fotografie.
