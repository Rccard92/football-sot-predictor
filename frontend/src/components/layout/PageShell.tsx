import type { ReactNode } from 'react'

/** Pannello condiviso di Master Pattern, Roadmap e Guida: dal 05/12/2026 segue i colori del marchio (Campo/Notte). */
export function PageShell({ children }: { children: ReactNode }) {
  return (
    <div className="pi-root">
      <style>{`
        .pi-root {
          --pi-bg: var(--c-bg);
          --pi-panel: var(--c-surface);
          --pi-panel-2: var(--c-surface-2);
          --pi-border: var(--c-border);
          --pi-text: var(--c-text);
          --pi-muted: var(--c-text-muted);
          --pi-accent: var(--c-brand);
          --pi-accent-2: var(--color-sky-600);
          --pi-pos: var(--color-emerald-600);
          --pi-neg: var(--color-red-600);
          --pi-warn: var(--color-amber-600);
          background:
            radial-gradient(1200px 400px at 15% -10%, color-mix(in oklab, var(--c-brand) 10%, transparent), transparent 60%),
            radial-gradient(900px 380px at 85% -5%, color-mix(in oklab, var(--color-sky-600) 8%, transparent), transparent 60%),
            var(--pi-bg);
          color: var(--pi-text);
          border: 1px solid var(--pi-border);
          border-radius: 18px;
          padding: 24px;
          min-height: calc(100vh - 90px);
        }
        .pi-section {
          background: var(--pi-panel);
          border: 1px solid var(--pi-border);
          border-radius: 14px;
          padding: 18px;
        }
        .pi-section-title {
          font-size: 11px;
          font-weight: 700;
          letter-spacing: 0.12em;
          text-transform: uppercase;
          color: var(--pi-accent);
        }
        .pi-kpi {
          position: relative;
          overflow: hidden;
          background: var(--pi-panel-2);
          border: 1px solid var(--pi-border);
          border-radius: 14px;
          padding: 14px 16px;
        }
        .pi-kpi::after {
          content: '';
          position: absolute;
          top: -40px; right: -40px;
          width: 120px; height: 120px;
          border-radius: 999px;
          background: radial-gradient(circle, color-mix(in oklab, var(--c-brand) 16%, transparent), transparent 70%);
          pointer-events: none;
        }
        .pi-tile {
          background: var(--pi-panel-2);
          border: 1px solid var(--pi-border);
          border-radius: 12px;
          padding: 12px 14px;
        }
        .pi-table { width: 100%; border-collapse: separate; border-spacing: 0; font-size: 12px; }
        .pi-table th {
          text-align: left;
          font-size: 10px;
          letter-spacing: 0.08em;
          text-transform: uppercase;
          color: var(--pi-muted);
          padding: 8px 10px;
          border-bottom: 1px solid var(--pi-border);
          position: sticky; top: 0;
          background: var(--pi-panel);
          z-index: 1;
        }
        .pi-table td {
          padding: 9px 10px;
          border-bottom: 1px solid var(--c-border);
          color: var(--pi-text);
          vertical-align: top;
        }
        .pi-table tbody tr:hover td { background: color-mix(in oklab, var(--c-brand) 6%, transparent); }
        .pi-input, .pi-select {
          background: var(--pi-panel-2);
          border: 1px solid var(--pi-border);
          color: var(--pi-text);
          border-radius: 9px;
          padding: 7px 10px;
          font-size: 13px;
        }
        .pi-btn {
          background: var(--pi-panel-2);
          border: 1px solid var(--pi-border);
          color: var(--pi-text);
          border-radius: 9px;
          padding: 7px 12px;
          font-size: 12px;
          cursor: pointer;
        }
        .pi-btn:disabled { opacity: 0.35; cursor: default; }
        .pi-chip {
          display: inline-flex; align-items: center; gap: 6px;
          background: color-mix(in oklab, var(--c-brand) 10%, transparent);
          border: 1px solid color-mix(in oklab, var(--c-brand) 30%, transparent);
          color: var(--pi-accent);
          border-radius: 999px;
          padding: 3px 10px;
          font-size: 11px;
          font-weight: 600;
        }
        .pi-scroll { overflow: auto; max-height: 460px; }
        .pi-scroll::-webkit-scrollbar { width: 10px; height: 10px; }
        .pi-scroll::-webkit-scrollbar-thumb { background: var(--c-border); border-radius: 8px; }
      `}</style>
      {children}
    </div>
  )
}

export function Section({
  title,
  note,
  children,
  className = '',
}: {
  title: string
  note?: ReactNode
  children: ReactNode
  className?: string
}) {
  return (
    <section className={`pi-section ${className}`}>
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="pi-section-title">{title}</h2>
        {note ? <div className="text-[11px]" style={{ color: 'var(--pi-muted)' }}>{note}</div> : null}
      </div>
      {children}
    </section>
  )
}
