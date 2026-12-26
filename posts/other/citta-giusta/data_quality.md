# Qualità dei dati

Dati: Il Sole 24 ORE, Qualità della Vita 2026 (14 dicembre 2026), licenza CC-BY-NC-4.0. Elaborazione e commenti miei.
File: `20261214QDV2026001.csv`. Tutti i numeri qui sotto sono calcolati da `analisi.py`.

## Struttura
| Controllo | Esito |
|---|---|
| Righe | 9.630 = 107 province × 90 indicatori |
| Duplicati (provincia + indicatore) | 0 |
| Valori mancanti | 0: l'imputazione prevista non viene mai applicata |
| Unità di misura e anno | una sola unità e un solo periodo per ciascun indicatore |
| Codici NUTS | 360 righe con spazi in coda, ripuliti |
| Nomi | 4 province hanno un nome Istat diverso da quello corrente (Bolzano, Monza e Brianza, Aosta, Reggio Emilia): uso quello corrente |

## Verifica con la classifica pubblicata
Applicando il metodo dichiarato dal Sole (0-1000 punti per indicatore, media semplice) ai valori del CSV si riottengono i punteggi pubblicati, con scarto massimo di 0,05 punti (arrotondamento). Il CSV è quindi coerente con la classifica e la direzione di lettura dei 90 indicatori è confermata. Lo script ricontrolla 7 province a ogni esecuzione.

## Anomalie
1. **Cagliari e Sud Sardegna** hanno valori identici in 5 indicatori: numero di pensioni di vecchiaia, indice di litigiosità, durata media dei procedimenti civili, indice di rotazione delle cause, quota di cause pendenti ultratriennali. Probabilmente il dato è disponibile solo per il territorio congiunto. Nessuno dei 5 entra nell'indice 25-35; entrano invece in PCA e cluster.
2. **Taranto, disoccupazione giovanile (15-24 anni): 67,9%**. La seconda più alta è Agrigento, 51,5%. Il valore è estremo ma coerente con il resto del profilo (occupazione 42,6%, la più bassa). Su fasce così strette la stima campionaria può essere molto incerta.
3. **Banda larga**: l'unità di misura parla di famiglie raggiunte da FTTC ad almeno 100 Mbit/s. Taranto è prima (95,1%), Milano 87ª (54,1%). Possibile spiegazione, da verificare: dove è diffusa la fibra fino a casa la copertura FTTC conta meno. Per questo non entra nell'indice; resta in PCA, regressione e modelli.
4. **Ingressi agli spettacoli** è un numero medio di biglietti *per spettacolo*: Crotone è prima (209,6). Non misura quanta cultura si consuma.
5. **Startup innovative = 0** nel Verbano-Cusio-Ossola e **saldo migratorio = 0** a Barletta-Andria-Trani: valori plausibili, non trattati come mancanti.

## Valori estremi
`output/outlier.csv` elenca 34 valori oltre 3 volte lo scarto interquartile. I più rilevanti: Arezzo, export al 137,8% del valore aggiunto; Potenza, 604 ore di Cig per impresa; Venezia, 1.043 giorni per i procedimenti civili; Trieste, 14,4 startup ogni 1.000 società.

## Province o capoluoghi?
Non tutti gli indicatori descrivono l'intera provincia.
- **Dichiarato nell'unità di misura:** illuminazione pubblica, consumi finali di energia.
- **Dedotto dalla fonte, non dichiarato nel CSV:** Pm10, Ecosistema urbano, mensilità per comprare casa (zona semicentrale), inflazione (comuni campione).

## Anni diversi
I periodi vanno dal 2022 (rischio alluvione, servizi comunali online) a novembre 2026 (farmacie, Terzo settore). L'indice del clima copre 2015-2025. Non è una fotografia di un solo momento.

## Indicatori che contengono altri indicatori
Otto sono indici sintetici: qualità della vita di donne, giovani, anziani e bambini, Ecosistema urbano, clima, sportività, qualità delle amministrazioni. In una PCA possono pesare due volte. Rifacendo la PCA senza questi otto, i primi due assi restano quasi identici (correlazione 0,998 e 0,999).
