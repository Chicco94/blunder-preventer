# blunder-preventer

Applicazione Streamlit per trasformare gli errori e le occasioni mancate nelle proprie partite pubbliche di Chess.com in esercizi di scacchi personalizzati.

L'analisi avviene **dopo la partita**. L'app non si collega a partite in corso, non invia mosse e non richiede credenziali Chess.com.

## Funzionalità implementate

- Importa fino a 100 partite recenti pubbliche attraverso la Published Data API di Chess.com.
- Legge e valida i PGN e identifica le mosse del giocatore indicato.
- Analizza le posizioni con un eseguibile Stockfish locale, tramite UCI e `python-chess`.
- Seleziona errori con una perdita configurabile in centipawn e occasioni di vittoria mancate; evita posizioni con mosse migliori di valore quasi equivalente.
- Genera problemi con scacchiera, posizione di partenza, mossa e linea suggerite, oltre ai dati della partita d'origine.
- Permette di risolvere ogni esercizio trascinando i pezzi sulla scacchiera interattiva e registra i tentativi.
- Separa lo **Studio** dall'**Importa partite** e mostra la coda degli esercizi nella sidebar.
- Gestisce i ripassi: una risposta errata imposta **Da rivedere 2**; le risposte corrette avanzano a **Da rivedere 1** e poi a **Risolto**. Gli esercizi risolti sono nascosti per impostazione predefinita.
- Dopo ogni risposta mostra lo stato e seleziona automaticamente il prossimo esercizio non risolto. La mossa migliore e la linea di soluzione restano nascoste per default e possono essere abilitate nelle preferenze.
- Mostra un feedback temporaneo sulla scacchiera (check verde, errore rosso o avviso giallo) e le icone di ripasso nella sidebar; sotto la scacchiera confronta le valutazioni Stockfish della mossa giocata e della migliore, in centipawn.
- Ricorda l'ultimo username Chess.com e il percorso Stockfish. Le partite già archiviate vengono saltate ai successivi import, a meno di attivare **Forza import partite già a DB**.
- Visualizza i dettagli della partita sotto la scacchiera, in un pannello espandibile.
- Può mostrare sulla scacchiera una freccia rossa sulla mossa giocata nella partita originale; l'opzione è configurabile nelle preferenze e disattivata per default.
- Usa pezzi SVG locali con licenza Apache 2.0, mantenendo attribuzione e licenza; non dipende da asset proprietari Chess.com.
- Salva partite, problemi e tentativi nelle tabelle PostgreSQL associate all'account. Il modulo storage mantiene SQLite per test e sviluppo locale.
- Richiede l'accesso Google OIDC e limita l'accesso alle email in `ALLOWED_EMAILS`. Partite, esercizi, tentativi e preferenze sono isolati per account.
- Consente all'account attivo di eliminare le partite importate per uno username Chess.com.

## Requisiti

- Python 3.11 o successivo.
- Un eseguibile Stockfish installato separatamente. L'app non scarica né distribuisce il motore.
- Connessione Internet per consultare i profili e gli archivi pubblici di Chess.com.

## Installazione e avvio

Su Windows, fai doppio clic su `start_app.bat` oppure eseguilo da PowerShell:

```powershell
.\start_app.bat
```

Prima del primo avvio, configura PostgreSQL e Google OIDC come descritto nella sezione **Database e autenticazione** qui sotto; senza queste impostazioni l'app non consente l'accesso.

Al primo avvio il launcher crea `.venv`, installa il progetto e le dipendenze; ai successivi avvia direttamente Streamlit. Se preferisci avviare l'app manualmente da PowerShell, installa le dipendenze con `python -m pip install -e .` e avvia con `python -m streamlit run app.py`.

1. Aprire l'indirizzo locale mostrato da Streamlit.
2. Aprire **Importa partite**, inserire lo username pubblico Chess.com, il numero di partite da esaminare, il percorso dell'eseguibile Stockfish e i parametri di analisi.
3. Premere **Importa e analizza**. L'avanzamento e gli errori di rete o del motore vengono mostrati nell'interfaccia.
4. In **Studio**, selezionare un esercizio dalla sidebar e trascinare un pezzo su una casella evidenziata; le mosse illegali non sono selezionabili. Dopo la risposta, l'app mostra lo stato e passa automaticamente al prossimo esercizio. Attivare **Mostra anche i risolti** per consultare i problemi completati.
5. Se un pedone raggiunge l'ultima traversa, scegliere il pezzo dal selettore che appare sulla scacchiera.
6. Aprire **Preferenze** nella sidebar per decidere se rivelare la mossa migliore e la linea dopo la risposta, e se visualizzare la freccia rossa della mossa giocata.
7. Nel pannello **Importa partite**, selezionare **Forza import partite già a DB** solo quando si vuole rianalizzare anche le partite già archiviate.

L'app autenticata richiede PostgreSQL: configura `DATABASE_URL` con la stringa Prisma come variabile segreta del servizio. In locale, imposta le variabili prima di avviare Streamlit:

```powershell
$env:DATABASE_URL = "postgresql://<utente>:<password>@<host>:5432/<database>?sslmode=require"
$env:ALLOWED_EMAILS = "tuo-indirizzo@example.com"
.\start_app.bat
```

### Database e autenticazione

L'autenticazione usa Google OIDC tramite le funzioni native `st.login()` / `st.user` di Streamlit. Crea un client OAuth in Google Cloud, autorizza come URI di reindirizzamento `http://localhost:8501/oauth2callback` per lo sviluppo e `https://<dominio-app>/oauth2callback` in produzione. Copia [.streamlit/secrets.toml.example](./.streamlit/secrets.toml.example) in `.streamlit/secrets.toml` e inserisci i valori del client e un `cookie_secret` casuale e robusto. Il file reale è ignorato da Git. In hosting, configura gli stessi parametri nella sezione Streamlit secrets e `DATABASE_URL` / `ALLOWED_EMAILS` come variabili segrete o d'ambiente. Per aggiungere più persone, separa le email con virgole in `ALLOWED_EMAILS`; se la lista è vuota, l'accesso viene negato.

Se `DATABASE_URL` è configurata, l'app crea automaticamente le tabelle mancanti nel database PostgreSQL all'avvio. Per creare manualmente lo schema, eseguire [schema.postgresql.sql](./schema.postgresql.sql) sul database scelto (che deve esistere già), ad esempio con `psql -d nome_database -f schema.postgresql.sql`. Le tabelle precedenti senza account vengono conservate come dati legacy e non vengono assegnate automaticamente a nessun utente; i nuovi dati usano tabelle account-scoped. I dati SQLite locali non vengono importati automaticamente. Non salvare mai credenziali nel repository o in chat. Per l'uso diretto del modulo storage nei test e nello sviluppo, SQLite resta disponibile se `DATABASE_URL` non è impostata; l'app Streamlit invece richiede PostgreSQL.

Il percorso dell'eseguibile può essere precompilato con `STOCKFISH_PATH`; rimane comunque modificabile dall'interfaccia.

### Attribuzione

I pezzi SVG Chessnut sono di Alexis Luengas, distribuiti con licenza Apache 2.0. I file originali e la licenza sono inclusi in `blunder_preventer/assets/chessnut/`; progetto originale: [chessnut-pieces](https://github.com/LexLuengas/chessnut-pieces).

### Test

Installare le dipendenze di sviluppo e lanciare i test:

```powershell
python -m pip install -e ".[dev]"
python -m pytest
```

I test usano PGN e risposte API sintetici; non richiedono un account Chess.com né Stockfish.

## Analisi e criteri

Il valore iniziale della perdita minima è 200 centipawn, modificabile nell'interfaccia. Un'occasione mancata è segnalata quando il motore valuta la posizione come vincente (almeno +3,00) ma la mossa giocata fa perdere tale vantaggio; gli altri scarti sopra soglia sono classificati come errori gravi. I punteggi sono espressi dal punto di vista del giocatore che deve muovere, anche per le mosse del Nero.

Se le due linee principali differiscono meno di 50 centipawn, la posizione non viene proposta come esercizio a soluzione unica. Le valutazioni sono stime dipendenti da versione, profondità e configurazione del motore: le soglie servono come filtro didattico, non come giudizio assoluto sulla qualità di una partita. Il risultato dell'analisi può cambiare modificando le impostazioni.

## Dati, privacy e limiti

- Viene usato solo lo username pubblico; password e token Chess.com non vengono richiesti o salvati.
- PGN, analisi e tentativi restano nel backend configurato e sono associati all'account Google autenticato. Usa l'azione **Elimina tutte le partite e gli esercizi** per cancellare i dati relativi allo username Chess.com selezionato.
- La password Google non viene ricevuta né salvata dall'app. L'account viene identificato con issuer e subject OIDC; l'email è usata per l'autorizzazione allowlist e per la visualizzazione.
- L'importazione rispetta la Published Data API e introduce una breve pausa tra le richieste agli archivi mensili. Errori HTTP, profili non disponibili e limiti API vengono segnalati.
- Sono disponibili solo le partite rese pubbliche e raggiungibili tramite gli archivi Chess.com. Partite private o PGN non validi non possono essere trasformati in esercizi.
- La scacchiera interattiva è costruita con il componente Streamlit v2 e non richiede servizi JavaScript esterni. Le promozioni offrono la scelta tra donna, torre, alfiere e cavallo.

## Licenze

Il progetto è distribuito secondo i termini in [LICENSE](./LICENSE). Le dipendenze runtime sono `python-chess` e Streamlit: verificare le rispettive licenze prima di ridistribuire un pacchetto. Stockfish è un programma GPL-3.0 separato, non incluso nel repository; chi lo installa o ridistribuisce deve rispettare la licenza del motore.

## Struttura

- `app.py` — pagine Streamlit per lo studio e l'importazione.
- `blunder_preventer/chessboard.py` — scacchiera interattiva drag-and-drop.
- `blunder_preventer/chesscom.py` — client della Published Data API.
- `blunder_preventer/analysis.py` — parsing PGN, analisi UCI e creazione problemi.
- `blunder_preventer/storage.py` — database locale, storico dei tentativi e stati di ripasso.
- `tests/` — test unitari senza rete o motore scacchistico.

## Riferimenti

- [Chess.com Published Data API](https://www.chess.com/news/view/published-data-api)
- [Stockfish](https://stockfishchess.org/)
- [python-chess](https://python-chess.readthedocs.io/)
