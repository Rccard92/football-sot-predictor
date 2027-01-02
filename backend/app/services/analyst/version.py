"""Versione del Diario e registro delle modifiche (Word unico di Giovanni del 30/12/2026, punto 7).

Ogni pubblicazione cambia VERSION e aggiunge una voce in cima a CHANGELOG. Ogni giocata salva la versione con cui e'
stata fatta (analyst_entries.tool_version).
"""

from __future__ import annotations

from typing import Any

VERSION = "2027.01.02"

CHANGELOG: list[dict[str, Any]] = [
    {
        "version": "2027.01.02",
        "date": "2027-01-02",
        "title": "Doppie visibili",
        "changes": [
            "Pulsante «Crea doppia» nella pagina Progressioni, «Aggiungi a doppia» in Tabella, scheda della gara e Giocate",
            "Finestra della doppia: due gambe, quota, puntata, book e consigli del tool di tutte e due le gare",
            "Riquadro «Doppie» per ogni analista nelle Progressioni e nella dashboard",
            "L'amministratore crea e toglie le doppie per ogni analista",
            "Terza doppia aperta: solo un avviso, si salva normalmente",
        ],
    },
    {
        "version": "2026.12.30",
        "date": "2026-12-30",
        "title": "Word unico del 30 dicembre",
        "changes": [
            "Segnali KPI di nuovo attivi e giorni dal 7 dicembre ricreati",
            "Puntata e utile delle schede uguali al registro delle progressioni, al centesimo",
            "Sotto quota 1,45 la puntata è quella di quota 1,45",
            "Tetto di giocate al giorno: solo un avviso (3 per Giovanni, 5 per Cristian)",
            "«Cosa potrebbe smentire» e «Notizia dell'ultima ora?» facoltativi",
            "Segni X e X PT in prova, con una cassa di prova per analista",
            "Doppie: CLV e vinte attese; avviso con due già aperte",
            "Fine mese: «Riporta a 1.000 €» o «Continua», con il Registro del capitale",
            "Percentuale al 2% il 1° di ogni mese; consiglio con il calo del 10%",
            "Riquadro «Consigli del tool» con la probabilità corretta",
            "Avviso quando un altro analista ha già giocato la partita",
            "Formati di 55 campionati in più",
        ],
    },
    {
        "version": "2026.12.20",
        "date": "2026-12-20",
        "title": "Cassa unica",
        "changes": ["Segni X e X PT nella cassa della progressione normale", "Notizia dell'ultima ora con ricerca automatica"],
    },
]
