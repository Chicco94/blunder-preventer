# blunder-preventer

Applicazione Streamlit per trasformare gli errori e le occasioni mancate nelle proprie partite pubbliche di Chess.com in esercizi di scacchi personalizzati.

L'analisi avviene **dopo la partita**. L'app non si collega a partite in corso, non invia mosse e non richiede credenziali Chess.com.

## Funzionalità implementate

- Importa fino a 100 partite recenti pubbliche attraverso la Published Data API di Chess.com.
- Legge e valida i PGN e identifica le mosse del giocatore indicato.
- Analizza le posizioni con un eseguibile Stockfish locale, tramite UCI e `python-chess`.
- Seleziona errori con una perdita configurabile in centipawn e occasioni di vittoria mancate; evita posizioni con mosse migliori di valore quasi equivalente.
- Classifica ogni esercizio come errore di apertura, tattico, posizionale o di finale; permette di filtrare gli esercizi per tipo nella sidebar.
- Genera problemi con scacchiera, posizione di partenza, mossa e linea suggerite, oltre ai dati della partita d'origine.
- Permette di risolvere ogni esercizio trascinando i pezzi sulla scacchiera interattiva e registra i tentativi.
- Negli esercizi, una mossa trascinata viene prima mostrata localmente, senza rerun di Streamlit: si possono controllare la posizione e gli aiuti aggiornati, quindi confermare la mossa o annullarla. Solo la conferma invia il tentativo al server per la verifica e la registrazione.
- Separa lo **Studio** dall'**Importa partite** e mostra la coda degli esercizi nella sidebar.
- Gestisce i ripassi: una risposta errata imposta **Da rivedere 2**; le risposte corrette avanzano a **Da rivedere 1** e poi a **Risolto**. Gli esercizi risolti sono nascosti per impostazione predefinita.
- Dopo ogni risposta mostra lo stato e seleziona automaticamente il prossimo esercizio non risolto. La mossa migliore e la linea di soluzione restano nascoste per default e possono essere abilitate nelle preferenze.
- Mostra un feedback temporaneo sulla scacchiera (check verde, errore rosso o avviso giallo) e le icone di ripasso nella sidebar; sotto la scacchiera confronta le valutazioni Stockfish della mossa giocata e della migliore, in centipawn.
- Ricorda l'ultimo username Chess.com e rileva Stockfish automaticamente. Le partite già archiviate vengono saltate ai successivi import, a meno di attivare **Forza import partite già a DB**.
- Visualizza i dettagli della partita sotto la scacchiera, in un pannello espandibile.
- Può mostrare sulla scacchiera una freccia rossa sulla mossa giocata nella partita originale; l'opzione è configurabile nelle preferenze e disattivata per default.
- Può mostrare in arancione la mossa dell'avversario che precede la posizione dell'esercizio; l'opzione è configurabile nelle preferenze e disattivata per default.
- Può mostrare in blu la risposta dell'avversario successiva alla mossa giocata nella partita; anche questa opzione è configurabile e disattivata per default.
- Permette di disegnare frecce viola sulla scacchiera con clic destro e trascinamento; ripetere la stessa freccia la rimuove. L'opzione è attiva per default e configurabile nelle preferenze; le frecce restano associate alla posizione durante la sessione.
- Evidenzia sulla scacchiera e in un riepilogo i pezzi inchiodati, i pezzi sospesi, le minacce di matto e di forchetta, gli squilibri tra attaccanti e difensori e i pezzi sovraccarichi. Le frecce gialle piene indicano gli attaccanti; quelle tratteggiate i difensori e i pezzi sovraccarichi. **Mostra/Nascondi annotazioni** aggiorna la vista senza ricaricare Streamlit.
- Le annotazioni sono euristiche: rilevano inchiodature al re, matto in una mossa, forchette candidate su re/donna/torre, pezzi non pedone attaccati e senza difensori, squilibri numerici di attaccanti/difensori e difensori unici di almeno due pezzi attaccati. Si aggiornano dalla posizione iniziale alle posizioni della linea Stockfish mostrata; non sostituiscono un'analisi completa del motore.
- Disegnare e rimuovere le frecce viola aggiorna solo la scacchiera nel browser e non provoca un rerun di Streamlit. Le frecce restano in memoria per esercizio nella scheda aperta e si azzerano ricaricando la pagina.
- Permette di mostrare la soluzione Stockfish salvata con l'esercizio e di scorrere sulla scacchiera la mossa migliore e fino a tre mosse successive usando i pulsanti freccia, senza ricaricare la pagina. **Torna all'esercizio** ripristina la posizione iniziale per poter provare una mossa anche dopo aver rivelato la soluzione. La consultazione viene registrata come "soluzione mostrata" senza segnare l'esercizio come risolto; **Prossimo esercizio** passa al successivo ancora da risolvere.
- Per rendere disponibili le frecce arancione e blu negli esercizi già importati, rianalizzare le partite con **Forza import partite già a DB** attivo.
- Per classificare gli esercizi già archiviati, rianalizzare le partite con **Forza import partite già a DB** attivo. Gli esercizi non ancora rianalizzati sono indicati come non classificati.
- Usa pezzi SVG locali con licenza Apache 2.0, mantenendo attribuzione e licenza; non dipende da asset proprietari Chess.com.
- Salva partite, problemi e tentativi in PostgreSQL nell'account personale. Il modulo storage mantiene SQLite per i test locali.
- È configurata per uso personale monoutente, senza login; l'accesso deve essere limitato tramite le impostazioni private dell'hosting.
- Consente di eliminare le partite importate per uno username Chess.com.
- Mostra nella sidebar la versione dell'app, per confrontarla con quella attesa dopo un deploy.
- Include un workflow GitHub Actions che ogni notte alle 00:00 (Europe/Rome) controlla le ultime 10 partite e analizza solo quelle non ancora archiviate.
- Include una pagina per giocare contro Stockfish con livelli indicativi 1600, 1800 e 2000 ELO, scelta del colore, annullamento mosse, linea della partita e risposta automatica del motore. La modalità **Conferma la mossa prima della risposta** è attiva per default e permette di consultare gli aiuti prima di avviare Stockfish; è disattivabile per ripristinare la risposta automatica immediata.
- Durante la partita mostra la valutazione Stockfish in centipawn convertiti in pedoni dal punto di vista del Bianco (o la distanza dal matto) e i pezzi catturati da ciascun lato.
- La partita contro il motore e le annotazioni vengono gestite nel browser con Stockfish WASM: le mosse non provocano rerun Streamlit né inviano la posizione al server. L'eseguibile WASM locale (circa 1,8 MB) viene caricato alla prima partita. Evidenzia pezzi sospesi, inchiodature, minacce di matto e forchetta, squilibri di attaccanti/difensori e sovraccarichi con le stesse euristiche della sezione Studio. Durante l'attesa di **Conferma mossa**, un worker client-side cerca anche un matto forzato dell'avversario entro tre mosse; questa categoria è selezionabile insieme agli altri aiuti e non avvia il calcolo della risposta Stockfish. La ricerca ha un limite di tempo/nodi e segnala quando non è riuscita a completare. Ogni categoria e i relativi gruppi di frecce si possono attivare o disattivare da **Configura gli aiuti sulla scacchiera**, senza ricaricare la pagina; tutte le opzioni sono attive per default e valgono per la scheda corrente.
- Le partite contro il motore sono temporanee e restano nella scheda aperta; non vengono salvate nel database e si azzerano ricaricando la pagina o avviando una nuova partita.

## Requisiti

- Python 3.11 o successivo.
- Stockfish installato nell'ambiente di esecuzione. Su Streamlit Community Cloud viene installato tramite `packages.txt`; l'app non include un eseguibile nel repository.
- Connessione Internet per consultare i profili e gli archivi pubblici di Chess.com.

## Installazione e avvio

Su Windows, fai doppio clic su `start_app.bat` oppure eseguilo da PowerShell:

```powershell
.\start_app.bat
```

Prima del primo avvio, configura PostgreSQL come descritto nella sezione **Database PostgreSQL** qui sotto.

Al primo avvio il launcher crea `.venv`, installa il progetto e le dipendenze; ai successivi avvia direttamente Streamlit. Se preferisci avviare l'app manualmente da PowerShell, installa le dipendenze con `python -m pip install -e .` e avvia con `python -m streamlit run app.py`.

1. Aprire l'indirizzo locale mostrato da Streamlit.
2. Aprire **Importa partite**, inserire lo username pubblico Chess.com, il numero di partite da esaminare e i parametri di analisi. Il motore Stockfish viene rilevato automaticamente.
3. Premere **Importa e analizza**. L'avanzamento e gli errori di rete o del motore vengono mostrati nell'interfaccia.
4. In **Studio**, selezionare un esercizio dalla sidebar e trascinare un pezzo su una casella evidenziata; le mosse illegali non sono selezionabili. Controllare la posizione provvisoria e gli aiuti, quindi scegliere **Conferma mossa** per inviare il tentativo o **Annulla mossa** per ripristinare la posizione. Dopo la conferma, l'app mostra lo stato e passa automaticamente al prossimo esercizio. Attivare **Mostra anche i risolti** per consultare i problemi completati.
5. Se un pedone raggiunge l'ultima traversa, scegliere il pezzo dal selettore che appare sulla scacchiera.
6. Aprire **Preferenze** nella sidebar per decidere se rivelare la mossa migliore e la linea dopo la risposta, e se visualizzare le frecce della mossa giocata (rossa), della precedente mossa avversaria (arancione) o della sua risposta successiva (blu).
7. Nel pannello **Importa partite**, selezionare **Forza import partite già a DB** solo quando si vuole rianalizzare anche le partite già archiviate.

### Database PostgreSQL

L'app è monoutente e non presenta una schermata di login. Se la pubblichi, configura l'hosting come **privato** o proteggi l'URL con un gateway di autenticazione; non esporre pubblicamente il servizio, perché chiunque lo raggiunga avrebbe accesso agli stessi dati e potrebbe cancellarli.

L'app richiede PostgreSQL. `DATABASE_URL` può essere impostata come variabile d'ambiente (ha precedenza) oppure come secret di Streamlit. In locale, il file `.streamlit/secrets.toml` deve contenere la chiave al livello principale:

```toml
DATABASE_URL = "postgresql://<utente>:<password>@<host>:5432/<database>?sslmode=require"
```

In alternativa, imposta la variabile prima di avviare Streamlit:

```powershell
$env:DATABASE_URL = "postgresql://<utente>:<password>@<host>:5432/<database>?sslmode=require"
.\start_app.bat
```

Se `DATABASE_URL` è configurata, l'app crea automaticamente le tabelle mancanti e verifica lo schema una sola volta per processo e database PostgreSQL, invece che a ogni rerun di Streamlit. Per creare manualmente lo schema, eseguire [schema.postgresql.sql](./schema.postgresql.sql) sul database scelto (che deve esistere già), ad esempio con `psql -d nome_database -f schema.postgresql.sql`. Le tabelle precedenti senza account vengono conservate come dati legacy; i nuovi dati sono scritti nell'account tecnico `single-user`. Eventuali dati già salvati in un account Google durante la versione precedente restano separati e non vengono trasferiti automaticamente. I dati SQLite locali non vengono importati automaticamente. Non salvare credenziali nel repository o in chat. Per i test locali il modulo storage usa SQLite se `DATABASE_URL` non è impostata; l'app Streamlit invece richiede PostgreSQL.

### Importazione notturna

Il workflow `.github/workflows/nightly-import.yml` usa GitHub Actions per avviare l'importazione a mezzanotte nel fuso `Europe/Rome`, adeguandosi all'ora legale. Per abilitarlo:

1. In GitHub, aprire **Settings → Secrets and variables → Actions** e aggiungere il repository secret `DATABASE_URL` con la stessa stringa di connessione PostgreSQL configurata nell'app. Non inserirla nel repository o nei log.
2. Eseguire almeno una volta **Importa e analizza** nell'app: il workflow usa lo username Chess.com salvato nel database.
3. Verificare che **Actions** sia abilitato nel repository. È possibile avviarlo o provarlo manualmente da **Actions → Import recent Chess.com games → Run workflow**.

Il job usa Stockfish e i parametri standard dell'importazione (10 partite, profondità 14, soglia 200 cp). Le partite già presenti sono saltate, senza forzare l'aggiornamento. Il workflow viene attivato alle 22:00 e alle 23:00 UTC per coprire i cambi dell'ora legale; solo l'esecuzione che cade nella mezzanotte italiana effettua l'importazione.

Stockfish viene cercato in `PATH` e nelle directory standard Linux; in locale viene rilevato anche l'eseguibile nella cartella `stockfish`. Per un percorso personalizzato, imposta la variabile d'ambiente `STOCKFISH_PATH` (non è più necessario inserirlo nell'interfaccia). Streamlit Community Cloud installa il pacchetto di sistema con [packages.txt](./packages.txt); per altri hosting Linux installa Stockfish nel container o nel sistema. Non copiare l'eseguibile Windows locale nel repository: l'ambiente Streamlit Cloud usa Linux.

### Attribuzione

I pezzi SVG Chessnut sono di Alexis Luengas, distribuiti con licenza Apache 2.0. I file originali e la licenza sono inclusi in `blunder_preventer/assets/chessnut/`; progetto originale: [chessnut-pieces](https://github.com/LexLuengas/chessnut-pieces).

La pagina di gioco usa [Stockfish.js 19.0.2](https://github.com/nmrugg/stockfish.js) (GPL-3.0; versione WASM lite single-threaded) e [chess.js 1.4.0](https://github.com/jhlywa/chess.js) (BSD-2-Clause). I file e l'avviso di licenza di chess.js sono inclusi in `blunder_preventer/assets/play/`; il testo GPL è in `stockfish/Copying.txt` e viene incluso anche nelle distribuzioni del pacchetto. I livelli ELO sono impostazioni UCI indicative del motore, non una garanzia di forza FIDE/Chess.com.

### Test

Installare le dipendenze di sviluppo e lanciare i test:

```powershell
python -m pip install -e ".[dev]"
python -m pytest
```

I test usano PGN e risposte API sintetici; non richiedono un account Chess.com né Stockfish.

## Analisi e criteri

La classificazione usa la perdita rispetto alla mossa migliore: **errore lieve** da 50 centipawn, **errore** da 100 e **errore grave** da 200. Un'**occasione mancata** si verifica quando il motore valuta la posizione come vincente (almeno +3,00) ma la mossa giocata scende sotto tale soglia. Il filtro minimo d'importazione resta configurabile (default 200 cp): riducendolo si includono anche errori meno gravi. I punteggi sono espressi dal punto di vista del giocatore che deve muovere, anche per le mosse del Nero.

Il tipo d'errore è una classificazione euristica singola: le prime 10 mosse sono apertura; successivamente, le posizioni senza donne e con materiale non-pedone complessivo fino a 26 pedoni (cavallo/alfiere 3, torre 5, donna 9) sono finali; nelle altre posizioni, una cattura, uno scacco o una promozione nella mossa migliore del motore o nella risposta immediata prevista dopo la mossa giocata indica un errore tattico; gli altri casi sono classificati come posizionali. La categoria di fase ha priorità su quella tattica. È una stima pratica, non una diagnosi scacchistica garantita.

Per aggiungere il campo di classificazione al database Prisma, eseguire:

```sql
ALTER TABLE account_puzzles ADD COLUMN IF NOT EXISTS error_type TEXT;
```

Le righe esistenti restano `NULL` finché le relative partite non vengono rianalizzate.

Se le due linee principali differiscono meno di 50 centipawn, la posizione non viene proposta come esercizio a soluzione unica. Le valutazioni sono stime dipendenti da versione, profondità e configurazione del motore: le soglie servono come filtro didattico, non come giudizio assoluto sulla qualità di una partita. Il risultato dell'analisi può cambiare modificando le impostazioni.

## Dati, privacy e limiti

- Viene usato solo lo username pubblico; password e token Chess.com non vengono richiesti o salvati.
- PGN, analisi e tentativi restano nel backend configurato nell'account personale. Usa l'azione **Elimina tutte le partite e gli esercizi** per cancellare i dati relativi allo username Chess.com selezionato.
- L'app non gestisce credenziali di accesso; la protezione dell'accesso è demandata alla configurazione privata dell'hosting.
- L'importazione rispetta la Published Data API e introduce una breve pausa tra le richieste agli archivi mensili. Errori HTTP, profili non disponibili e limiti API vengono segnalati.
- Sono disponibili solo le partite rese pubbliche e raggiungibili tramite gli archivi Chess.com. Partite private o PGN non validi non possono essere trasformati in esercizi.
- La scacchiera interattiva è costruita con il componente Streamlit v2 e non richiede servizi JavaScript esterni. Le promozioni offrono la scelta tra donna, torre, alfiere e cavallo.

## Licenze

Il progetto è distribuito secondo i termini in [LICENSE](./LICENSE). Le icone SVG di valutazione in `blunder_preventer/assets/brilliance_v2/svg/` sono state fornite dall'utente, che ne dichiara il libero utilizzo. Le dipendenze runtime sono `python-chess` e Streamlit: verificare le rispettive licenze prima di ridistribuire un pacchetto. Stockfish è un programma GPL-3.0 separato, non incluso nel repository; chi lo installa o ridistribuisce deve rispettare la licenza del motore.

## Struttura

- `app.py` — pagine Streamlit per lo studio e l'importazione.
- `blunder_preventer/chessboard.py` — scacchiera interattiva drag-and-drop.
- `blunder_preventer/chesscom.py` — client della Published Data API.
- `blunder_preventer/analysis.py` — rilevamento Stockfish, parsing PGN, analisi UCI e creazione problemi.
- `blunder_preventer/storage.py` — database locale, storico dei tentativi e stati di ripasso.
- `packages.txt` — installazione del motore Stockfish su Streamlit Community Cloud.
- `tests/` — test unitari senza rete o motore scacchistico.

## Riferimenti

- [Chess.com Published Data API](https://www.chess.com/news/view/published-data-api)
- [Stockfish](https://stockfishchess.org/)
- [python-chess](https://python-chess.readthedocs.io/)
