# Metodo

Dati: Il Sole 24 ORE, Qualità della Vita 2026 (14 dicembre 2026), licenza CC-BY-NC-4.0. Elaborazione e commenti miei.

Per replicare: `python -m venv venv && venv/bin/pip install -r requirements.txt && venv/bin/python analisi.py`. Basta il CSV nella stessa cartella; con `giochi.py` e `confini_province.json` si ricalcolano anche somiglianze e quiz. Semi casuali fissi.

## Preparazione
- **Macro-aree** dal codice NUTS: Nord (ITC, ITH; comprende l'Emilia-Romagna), Centro (ITI), Sud e Isole (ITF, ITG; comprende l'Abruzzo).
- **Mancanti:** mediana di macro-area, solo come salvaguardia. Non ce ne sono.
- **Winsorizing al 5%:** i 5 valori più alti e più bassi di ogni indicatore sono portati alla soglia. Riduce il peso degli estremi, ma toglie a Milano parte del suo vantaggio: senza, passa dal 7° al 2° posto.
- **Z-score:** 0 = media delle 107 province, non ponderata per popolazione.

## Direzione degli indicatori
Per i 90 indicatori vale la direzione del Sole, verificata ricostruendo la classifica. In `indicatori_mappa.csv` segno come neutri o ambigui, per un 25-35enne, 16 indicatori. È un giudizio mio. Nessuno di questi entra nell'indice.

## PCA
Su tutti i 90 indicatori, dopo winsorizing e standardizzazione. PC1 spiega il 31,7% della varianza, PC2 il 10,4%, PC3 il 7,9%; ne servono 11 per il 70%.
- **PC1, benessere economico e lavoro:** correla con occupazione (0,93), valore aggiunto (0,92) e, in negativo, mancata partecipazione al lavoro (−0,89).
- **PC2, densità urbana:** percezione di insicurezza (0,70), banda larga (0,67), furti con strappo (0,65) da un lato; Terzo settore (−0,68), anziani (−0,66), farmacie (−0,64) dall'altro.
- **PC3, servizi e turismo contro manifattura:** ristoranti (0,72), librerie (0,64) contro pagamenti puntuali (−0,44) e Pm10 (−0,43). Interpretazione più debole.

## Cluster
K-means sulle prime 11 componenti, k da 2 a 8. Con k=2 si hanno la silhouette più alta (0,32) e la massima stabilità (ARI medio 0,97 su 200 ricampionamenti; accordo con Ward 0,82). Una silhouette di 0,32 indica gruppi reali ma sfumati. Con k=4 la lettura è più ricca, ma la stabilità scende a 0,68: va presentata come descrizione, non come struttura certa.

## Indice 25-35
Otto dimensioni, 21 indicatori; in ciascuna, media semplice degli indicatori orientati. I pesi delle fasi sono scelte mie, non stime.

| Dimensione | Base | Fare ricerca | Primo lavoro in azienda | Mettere da parte | Vivere la città | Rallentare | Uguali |
|---|---|---|---|---|---|---|---|
| Lavoro e carriera | 30 | 20 | 40 | 30 | 15 | 10 | 12,5 |
| Costo della vita | 20 | 25 | 25 | 50 | 5 | 20 | 12,5 |
| Formazione e cultura | 15 | 25 | 5 | 2 | 35 | 5 | 12,5 |
| Vita sociale | 10 | 10 | 10 | 3 | 25 | 15 | 12,5 |
| Servizi digitali | 10 | 10 | 8 | 5 | 10 | 5 | 12,5 |
| Sicurezza | 5 | 3 | 5 | 5 | 5 | 20 | 12,5 |
| Salute e ambiente | 5 | 3 | 4 | 3 | 0 | 25 | 12,5 |
| Dinamicità demografica | 5 | 4 | 3 | 2 | 5 | 0 | 12,5 |

Differenze rispetto allo script di partenza:
1. **Tolto "Qualità della vita dei giovani":** è un indice composito del Sole. Lo uso come termine di confronto.
2. **Tolto "Famiglie con Isee basso":** misura la povertà delle famiglie, non i prezzi.
3. **"Comuni con servizi interamente online" al posto della banda larga:** la banda larga misura la copertura FTTC. Il nuovo indicatore riguarda la burocrazia digitale, non la connessione per lavorare da casa, ed è del 2022.
4. **Dimensioni ristandardizzate:** altrimenti il peso reale non corrisponde a quello dichiarato.

## Quanto è solido
- **Pesi casuali:** 2.000 estrazioni uniformi e 2.000 vicine ai pesi base (Dirichlet, concentrazione 50).
- **Multiverso:** 8.100 versioni, cioè 162 combinazioni di metodo per 50 vettori di pesi. Cambiano winsorizing (0, 5, 10%), scala (z-score, min-max, ranghi), indicatori di costo (3), servizi digitali (3) e vita sociale (2).
- **Preferenze inverse:** 100.000 vettori di pesi uniformi; per ognuno, quale delle sette province della storia è prima. "Mai" significa in nessuna delle 100.000 estrazioni.

Gli intervalli misurano l'effetto delle scelte, non l'errore dei dati.

## Province simili
Distanza euclidea sulle 11 componenti. `province_simili.csv` indica se la provincia resta tra le prime 3 anche con sole 3 componenti.

## Regressione
Retribuzione media su 5 indicatori standardizzati, OLS con errori HC3. **Tolta "mensilità per comprare casa"**: contiene la retribuzione al denominatore. VIF massimo 2,0, quindi la ridge non è necessaria (risultati simili; la banda larga qui resta tra i predittori). È una descrizione di associazioni tra province: non dice che cosa determina gli stipendi, né vale per i singoli.

## Machine learning
Tutte le valutazioni sono fuori campione, senza gli otto indici compositi.
- **Geografia:** regressione logistica e random forest prevedono la macro-area, 10 gruppi ripetuti 5 volte. Accuratezza 90% e 87%, contro il 44% della classe più frequente. Le province "fuori posto" sono quelle sbagliate dalla media dei due modelli.
- **Retribuzione:** ridge, random forest, extra trees, gradient boosting. Esclusi gli indicatori che contengono lo stipendio o quasi: mensilità per la casa, esposizione debitoria, valore aggiunto, pensioni. Due prove: province nuove (10 gruppi, 3 ripetizioni) e intere regioni nuove. La ridge è la migliore in entrambe (R² 0,88 e 0,86). Con 107 osservazioni è un risultato atteso.
- **Scarto dall'atteso:** differenza tra retribuzione osservata e prevista fuori campione. Non misura equità né merito.

## Mappa
Confini Istat 2023 da openpolis/geojson-italy (CC-BY), semplificati con `prepara_mappa.py`. Il CSV usa ancora Sud Sardegna, quindi non vanno bene i confini 2026.

## Limiti
- Il CSV non contiene in modo esplicito affitti, trasporti, posti di ricerca o qualità degli atenei.
- "Costo della vita" è un nome generoso: contiene prezzo delle case in rapporto allo stipendio, *variazione* dei prezzi e famiglie con Isee basso, che è una misura di povertà.
- "Vita sociale" si regge su due soli indicatori.
- Le medie provinciali non descrivono quartieri; gli anni di riferimento sono diversi.
- La retribuzione è una media lorda annua di tutti i dipendenti, non di chi ha 25-35 anni.

## Le parti interattive
I dati li prepara `giochi.py`; il codice che li disegna è dentro la pagina. Nessuna libreria esterna; le risposte del quiz non vengono inviate.

**L'orogenesi dei dati.** Quota di una provincia = somma sugli 8 temi di peso × (punteggio − minimo italiano), divisa per la somma di peso × (massimo − minimo), per 100. È una trasformazione lineare dell'indice: stessa classifica, scala 0-100, e gli otto addendi (gli strati) sommano esattamente alla quota. La cima è nel punto della provincia più lontano dai confini; i pendii sono interpolati e servono solo al disegno.

**L'Italia senza geografia.** Distanza euclidea sulle 11 componenti principali, le stesse usate per le province simili. Disegno: t-SNE (perplexity 18, avvio PCA, seme 0), rotazione per avvicinarsi alla mappa vera, poi separazione delle pastiglie sovrapposte. Nel disegno il 91% delle province ha la sua più simile tra le cinque più vicine; sulla mappa geografica il 47%. I collegamenti mostrati al clic usano le distanze complete. I km sono in linea d'aria tra i centri delle province, ricavati dalla mappa semplificata e arrotondati alla decina. Risultati in `output/gemelle.csv` e `output/somiglianza.csv`.

**Quiz.** 20 domande. Le risposte non sono scritte a mano: `giochi.py` le calcola dal CSV e si ferma se una risposta non è unica. Elenco in `output/quiz.json`.

**Storico 1990-2026.** Posizione nella classifica generale delle sole sette province dell'articolo, letta il 26 dicembre 2026 dalle pagine storiche del Sole 24 ORE, a cui rimandano i nomi nel grafico. Non è nel CSV e non la distribuisco come file. La posizione 2026 coincide con quella del CSV. Nel tempo sono cambiati numero di province e indicatori: il confronto tra anni è indicativo.
