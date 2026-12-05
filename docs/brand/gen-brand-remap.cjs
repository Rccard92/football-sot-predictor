// genera frontend/src/styles/brand-remap.css: scale Tailwind -> colori del marchio, per Campo e Notte
const steps = [50, 100, 200, 300, 400, 500, 600, 700, 800, 900, 950]
// luminosita' OKLCH per gradino
const L = {
  campo: [0.975, 0.952, 0.905, 0.835, 0.72, 0.62, 0.53, 0.45, 0.38, 0.31, 0.22],
  notte: [0.245, 0.27, 0.315, 0.38, 0.52, 0.63, 0.71, 0.79, 0.86, 0.92, 0.96],
}
// quota di saturazione per gradino (sfondi tenui, testi pieni)
const F = {
  campo: [0.15, 0.27, 0.45, 0.65, 0.88, 1, 1, 0.92, 0.8, 0.68, 0.55],
  notte: [0.22, 0.28, 0.38, 0.55, 0.85, 0.95, 1, 0.85, 0.62, 0.38, 0.22],
}
// famiglie: tinta (hue) e saturazione massima
const fam = {
  slate: { h: 158, c: 0.02 }, gray: { h: 158, c: 0.02 }, zinc: { h: 158, c: 0.02 }, neutral: { h: 158, c: 0.015 }, stone: { h: 158, c: 0.015 },
  emerald: { h: 157, c: 0.13 }, green: { h: 152, c: 0.13 }, teal: { h: 178, c: 0.1 }, lime: { h: 128, c: 0.17 },
  red: { h: 25, c: 0.19 }, rose: { h: 15, c: 0.18 },
  amber: { h: 70, c: 0.15 }, yellow: { h: 88, c: 0.14 }, orange: { h: 48, c: 0.16 },
  sky: { h: 168, c: 0.08 }, blue: { h: 157, c: 0.12 }, cyan: { h: 205, c: 0.08 }, indigo: { h: 268, c: 0.11 },
  violet: { h: 300, c: 0.11 }, purple: { h: 305, c: 0.11 }, fuchsia: { h: 330, c: 0.12 }, pink: { h: 350, c: 0.12 },
}
// blu e azzurro (pulsanti, selezioni) seguono il verde del marchio; indaco e viola restano distinti
// ritocchi: il verde del marchio e i neutri coincidono con i token
const fixed = {
  campo: {
    'slate-50': '#f6f7f4', 'slate-200': '#dde3de', 'slate-600': '#5b6b62', 'slate-900': '#1c2420',
    'emerald-600': '#0b5d3b', 'emerald-700': '#0a5034', 'emerald-800': '#063d27', 'emerald-50': '#eef7f1', 'emerald-100': '#e3f1e8',
    'green-600': '#0b5d3b', 'green-700': '#0a5034',
    // il blu era il colore 'primario' delle vecchie pagine: diventa il verde del marchio
    'blue-600': '#0b5d3b', 'blue-700': '#0a5034', 'blue-800': '#063d27', 'blue-50': '#eef7f1', 'blue-100': '#e3f1e8',
  },
  notte: {
    'slate-50': '#182920', 'slate-100': '#1d2e26', 'slate-200': '#22342b', 'slate-500': '#8fa39a', 'slate-900': '#e8f0eb', 'slate-950': '#f3f7f4',
    'emerald-500': '#13a35a', 'emerald-600': '#2fbf73', 'blue-500': '#13a35a', 'blue-600': '#2fbf73',
  },
}
const fmt = (n) => +n.toFixed(3)
let out = `/* GENERATO (05/12/2026): i colori di Tailwind usati in tutte le pagine diventano quelli del marchio.
 * Campo = chiaro, Notte = scuro. Cosi' ogni sezione segue l'interruttore senza riscrivere le classi una per una.
 * Rigenerare con: node docs/brand/gen-brand-remap.cjs > frontend/src/styles/brand-remap.css (non modificare a mano i singoli valori). */\n`
for (const mode of ['campo', 'notte']) {
  out += mode === 'campo' ? `:root,\n[data-mode='campo'] {\n` : `[data-mode='notte'] {\n`
  for (const [name, { h, c }] of Object.entries(fam)) {
    steps.forEach((s, i) => {
      const key = `${name}-${s}`
      const v = fixed[mode][key] ?? `oklch(${fmt(L[mode][i] * 100)}% ${fmt(c * F[mode][i])} ${h})`
      out += `  --color-${key}: ${v};\n`
    })
  }
  out += mode === 'campo' ? `  --color-white: #ffffff;\n` : `  --color-white: #13201a;\n  --color-black: #000000;\n  color-scheme: dark;\n`
  out += `}\n`
}
out += `
/* tutto piu' stondato (05/12/2026) */
:root {
  --radius-sm: 0.375rem;
  --radius-md: 0.5rem;
  --radius-lg: 0.75rem;
  --radius-xl: 1rem;
  --radius-2xl: 1.25rem;
}
`
process.stdout.write(out)
