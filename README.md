# blunder-preventer

Applicazione per trasformare gli errori e le occasioni mancate nelle proprie partite di Chess.com in esercizi di tattica personalizzati.

> **Stato del progetto:** fase di pianificazione. Il repository non contiene ancora l'applicazione. Le scelte tecniche qui sotto sono una proposta per l'MVP e andranno confermate nella prima attività.

## Obiettivo

Importare le partite pubbliche di un giocatore, analizzarle con un motore scacchistico gratuito e riproporre le posizioni più istruttive come problemi da risolvere. L'obiettivo è imparare dagli errori già commessi, non ricevere suggerimenti durante una partita in corso.

### Cosa farà l'MVP

- Accettare lo username Chess.com e il numero di partite recenti da considerare.
- Recuperare le partite disponibili tramite la [Published Data API di Chess.com](https://www.chess.com/news/view/published-data-api).
- Analizzare le mosse con [Stockfish](https://stockfishchess.org/), un motore open source, eseguito localmente tramite il protocollo UCI.
- Individuare:
  - **errori gravi**: mosse che peggiorano sensibilmente la valutazione o fanno perdere una posizione vinta;
  - **occasioni mancate**: mosse per cui esisteva una continuazione nettamente migliore, in particolare una tattica o una possibilità di vittoria non sfruttata.
- Creare esercizi dalla posizione prima della mossa giocata, indicando il colore da muovere e una linea di soluzione.
- Permettere di risolvere gli esercizi senza mostrare la soluzione in anticipo e di rivedere i tentativi.
- Conservare localmente risultati e progressi, evitando di ripetere analisi già eseguite quando i dati non sono cambiati.

### Fuori ambito

- Assistenza, suggerimenti o analisi durante partite in corso.
- Automazione dell'account Chess.com, invio di mosse o accesso a partite private.
- Promessa che ogni esercizio abbia una sola mossa vincente: le posizioni ambigue dovranno essere filtrate o presentate con tutte le soluzioni valide.

## Flusso utente

1. L'utente inserisce il proprio username pubblico e il numero di partite recenti.
2. L'applicazione consulta gli archivi disponibili, scarica i PGN e identifica il colore giocato dall'utente.
3. Stockfish valuta le posizioni e confronta le mosse giocate con le migliori continuazioni trovate.
4. Le posizioni candidate vengono filtrate e salvate come problemi con la mossa corretta e la relativa linea di gioco.
5. L'utente risolve i problemi, riceve un riscontro e può rivedere la partita e la spiegazione dopo il tentativo.

## Proposta tecnica per l'MVP

La proposta iniziale è un'applicazione locale in Python:

- **Interfaccia:** Streamlit, per realizzare rapidamente il flusso di importazione e studio.
- **Scacchi e PGN:** `python-chess`, per leggere i PGN, gestire le posizioni e comunicare con un motore UCI.
- **Motore:** eseguibile Stockfish installato localmente dall'utente; profondità o tempo di analisi configurabili.
- **Persistenza:** SQLite per partite, analisi, problemi e tentativi.
- **Dati:** Published Data API pubblica di Chess.com, senza password o token dell'account.

La scelta definitiva di stack e interfaccia è il primo punto della roadmap. L'analisi locale mantiene i PGN e i progressi sul dispositivo e non richiede un servizio cloud. La disponibilità degli archivi dipende dai dati pubblicati da Chess.com: l'applicazione dovrà gestire profili o partite non disponibili, errori di rete e limiti di richiesta senza fallimenti silenziosi.

### Criteri iniziali per i problemi

La valutazione di un motore è una stima e può cambiare con profondità, tempo, versione e configurazione. Il rilevamento userà quindi soglie configurabili e confronterà le valutazioni dal punto di vista del giocatore che muove, gestendo correttamente cambi di lato e posizioni di matto. Come punto di partenza da calibrare, si può considerare grave una perdita di almeno 200 centipawn oppure il passaggio da posizione vincente a patta/sconfitta. Sarà inoltre necessario confrontare le migliori linee, non solo il punteggio, per riconoscere occasioni tattiche mancate ed evitare falsi positivi.

Un esercizio dovrà includere almeno FEN, colore da muovere, partita e numero di mossa di origine, mossa/linea attesa e valutazioni prima e dopo la mossa. Le posizioni senza una soluzione sufficientemente chiara, duplicate o non riproducibili non dovranno essere proposte come problemi.

## Dati, privacy e licenze

- L'utente fornisce soltanto uno username pubblico; non chiediamo credenziali Chess.com.
- PGN, analisi e progressi rimangono in locale nell'MVP. La cancellazione dei dati importati fa parte dei requisiti.
- L'importazione deve rispettare le condizioni d'uso e le indicazioni della Published Data API, compresi eventuali limiti di frequenza.
- Stockfish è distribuito con licenza GPL-3.0. Prima di distribuire l'eseguibile o pacchettizzare l'applicazione sarà necessario verificare gli obblighi di licenza applicabili; l'MVP può richiedere un'installazione locale del motore.
- Le dipendenze e le relative licenze dovranno essere verificate e documentate prima della distribuzione.

## Roadmap / to-do

Le attività sono ordinate per dipendenza; tutte sono inizialmente da avviare.

1. **Definire ambito e architettura** — confermare interfaccia e stack, flusso MVP, privacy e criteri di accettazione.
2. **Importare le partite da Chess.com** — recuperare gli archivi pubblici e selezionare le ultime *N* partite, con gestione di rete e limiti API.
3. **Normalizzare e filtrare i PGN** — validare partite e metadati, gestire casi non supportati e impedire importazioni duplicate.
4. **Analizzare le mosse con Stockfish** — collegare il motore UCI e calcolare valutazioni e continuazioni migliori per ogni posizione rilevante.
5. **Generare problemi dagli errori** — identificare errori gravi e occasioni mancate; creare FEN, soluzioni e filtri per posizioni ambigue o duplicate.
6. **Salvare problemi e progressi localmente** — introdurre persistenza SQLite, riuso delle analisi e cancellazione dei dati.
7. **Realizzare il flusso di studio** — creare l'interfaccia di configurazione, analisi, risoluzione e revisione dei problemi.
8. **Verificare e documentare il rilascio** — aggiungere test con PGN campione, controllare casi limite e documentare installazione, licenze e limiti.

## Riferimenti

- [Chess.com Published Data API](https://www.chess.com/news/view/published-data-api)
- [Stockfish](https://stockfishchess.org/)
- [python-chess](https://python-chess.readthedocs.io/)
