# Server MCP del Cecchino

Servizio Railway separato che dà a Claude accesso **in sola lettura** a dati, dashboard e audit del Cecchino.

- Endpoint MCP: `https://<dominio>/mcp` (streamable HTTP). Accesso con `Authorization: Bearer <MCP_ACCESS_TOKEN>`.
- `/health` libero per il controllo di Railway.
- Variabili: `BACKEND_URL`, `AUDIT_API_TOKEN` (uguale a quella del backend), `MCP_ACCESS_TOKEN`.
- Avvio: `python server.py`.

Strumenti: panoramica, SQL di sola lettura, tabelle e colonne, consumo API, job, salute dei dati,
confronto dei motori, lettura GET di qualunque indirizzo `/api/...` della dashboard.
Nessuno strumento scrive: il backend esegue le letture di audit in transazioni READ ONLY.

Unica eccezione dal 08/12/2026, l'analista AI della V5 (docs/v5/esami/ANALISTA_AI_PREREGISTRAZIONE.md):
`cecchino_v5_dossier` (elenco del giorno e dossier compatto di una partita), `cecchino_v5_giudica` (salva il
giudizio sulle giocate della scheda di una partita, solo prima del calcio d'inizio, solo con `MCP_ACCESS_TOKEN`, solo
nelle tabelle dell'analista) e `cecchino_v5_analista_prova` (stato della prova e giudizi con gli esiti).

Collegamento da Claude Code:

```bash
claude mcp add --transport http cecchino https://<dominio>/mcp --header "Authorization: Bearer <MCP_ACCESS_TOKEN>"
```

## Connettore dall'app Claude (dal 20/12/2026)

Telefono, claude.ai e app desktop: Impostazioni → Connettori → Aggiungi connettore personalizzato, indirizzo
`https://<dominio>/mcp`, nessun client id. L'app apre la pagina di accesso del server: email e password di un
account **amministratore** del Cecchino. Il controllo lo fa il backend (`/api/auth/login`, con blocco dopo i
tentativi sbagliati e registro degli accessi); la sessione aperta per il controllo viene chiusa subito.

- `oauth.py`: OAuth 2.1 con PKCE e registrazione dinamica del client. Niente tabelle: client, codici e gettoni sono
  firmati (HMAC) con `OAUTH_SIGNING_KEY`, o con una chiave derivata da `MCP_ACCESS_TOKEN` se manca.
- Gettone di accesso 1 ora (l'app lo rinnova da sola), rinnovo 60 giorni.
- Indirizzi di ritorno ammessi: solo `https://claude.ai/...`, `https://claude.com/...` e indirizzi locali.
- Per scollegare tutti i dispositivi: imposta (o cambia) `OAUTH_SIGNING_KEY` sul servizio.
- `MCP_ACCESS_TOKEN` e le chiavi personali `cck_...` continuano a valere come prima.
