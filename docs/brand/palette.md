# CECCHINO — palette colori

Scelta il 05/12/2026. Un'unica identità con due temi: **Campo** (chiaro) e **Notte** (scuro).
L'utente sceglie il tema con l'interruttore; di partenza si segue l'impostazione del dispositivo.

Marchio: monogramma C-mirino con punto rosso, scritta CECCHINO (bozza in `cecchino-marchio-C-bozza.png`,
da ridisegnare in vettoriale togliendo la stanghetta interna sinistra della C).

## Regole

- **Il rosso mirino è solo del marchio** (il punto del logo e pochi accenti). Non si usa per dire "persa".
- **Persa** ha un suo rosso, più scuro e su fondo tenue, diverso dal rosso mirino.
- **Vinta** usa una tinta del verde (Campo) o il lime (Notte), non il verde pieno del marchio.
- Al massimo due colori di brand per schermata, oltre ai neutri.

## Token

| Token | Uso | Campo (chiaro) | Notte (scuro) |
|---|---|---|---|
| `--c-bg` | Fondo pagina | `#F6F6F2` gesso | `#0A120E` notte |
| `--c-surface` | Schede, pannelli | `#FFFFFF` | `#13201A` |
| `--c-border` | Bordi sottili | `#DDE3DE` | `#22342B` |
| `--c-text` | Testo principale | `#1C2420` inchiostro | `#E8F0EB` |
| `--c-text-muted` | Testo secondario | `#5B6B62` | `#8FA39A` |
| `--c-brand` | Verde del marchio, titoli, link | `#0B5D3B` verde campo | `#13A35A` verde brand |
| `--c-brand-strong` | Hover, intestazioni | `#063D27` verde profondo | `#0E7D45` |
| `--c-brand-tint` | Fondi tenui verdi | `#E3F1E8` menta | `#173126` |
| `--c-cta` | Pulsante principale | `#0B5D3B` (testo `#FFFFFF`) | `#B8F23A` lime (testo `#0A120E`) |
| `--c-mirino` | Punto del logo, accento raro | `#E63946` | `#FF4D5A` |
| `--c-win-bg` / `--c-win-text` | Esito vinta | `#E3F1E8` / `#0B5D3B` | `#B8F23A` / `#0A120E` |
| `--c-loss-bg` / `--c-loss-text` | Esito persa | `#FDECEC` / `#B42318` | `#3A1418` / `#FF6B75` |
| `--c-warn-bg` / `--c-warn-text` | Avvisi, in attesa | `#FEF3C7` / `#92400E` | `#3A2E10` / `#F5B841` |

Contrasti principali verificati per testo normale (WCAG AA, almeno 4,5:1): bianco su verde campo circa 7,9:1;
testo secondario su bianco circa 5,5:1; testo secondario Notte su superficie circa 5,9:1; persa su fondo tenue circa 5,9:1.
