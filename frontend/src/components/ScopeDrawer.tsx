import { ChevronDown, Info } from 'lucide-react';

const COMMON_PATTERNS = [
  'Contact irritation or allergy-like rash',
  'Light or dark fine-scaly patches (pityriasis versicolor)',
  'Fungal / ringworm-like circular patches (tinea)',
  'General dry, rough, or flaky skin (xerosis)',
  'Acne / pimple-like bumps',
  'Inflamed hair-follicle bumps (folliculitis)',
  'Hives / transient raised welts (urticaria)',
  'Eczema-like dry, itchy patches',
  'Bite-like or clustered itchy bumps',
  'Dark spots / uneven pigmentation (melasma / PIH)',
  'Psoriasis-like scaly plaques',
];

const URGENT_PATTERNS = [
  'Pearly or ulcerated spot (urgent check — BCC-like pattern)',
  'Crusted or non-healing growth (urgent check — SCC-like pattern)',
  'Irregular dark or changing spot (urgent check — melanoma-like pattern)',
];

export function ScopeDrawer({ summaryLabel }: { summaryLabel: string }) {
  return (
    <details className="dc-card group mb-4 overflow-hidden">
      <summary className="flex cursor-pointer list-none items-center justify-between gap-3 px-4 py-3 text-xs font-medium uppercase tracking-wider text-[var(--ink-secondary)] transition hover:bg-[var(--surface-elevated)] hover:text-[var(--ink-primary)]">
        <span className="inline-flex items-center gap-2">
          <Info className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{summaryLabel}</span>
        </span>
        <ChevronDown
          className="h-4 w-4 shrink-0 transition-transform group-open:rotate-180"
          aria-hidden="true"
        />
      </summary>
      <div className="border-t border-[var(--border-soft)] bg-[var(--surface-elevated)] px-4 py-4 text-xs leading-relaxed text-[var(--ink-secondary)]">
        <p className="font-semibold text-[var(--ink-primary)]">
          This POC demo screens for these 11 common visual patterns:
        </p>
        <ul className="mt-2.5 grid grid-cols-1 gap-x-6 gap-y-1.5 sm:grid-cols-2">
          {COMMON_PATTERNS.map((label) => (
            <li key={label} className="flex items-start gap-2">
              <span
                className="mt-1.5 h-1.5 w-1.5 shrink-0 bg-[var(--ink-primary)]"
                aria-hidden="true"
              />
              <span>{label}</span>
            </li>
          ))}
        </ul>
        <p className="mt-3 border-t border-[var(--border-soft)] pt-3 font-semibold text-[var(--ink-primary)]">
          Urgent in-person check patterns (high-risk flags, never a diagnosis):
        </p>
        <ul className="mt-2 space-y-1.5">
          {URGENT_PATTERNS.map((label) => (
            <li key={label} className="flex items-start gap-2">
              <span
                className="mt-1.5 h-1.5 w-1.5 shrink-0"
                style={{ backgroundColor: 'var(--warn-icon)' }}
                aria-hidden="true"
              />
              <span>{label}</span>
            </li>
          ))}
        </ul>
        <p className="mt-3 border-t border-[var(--border-soft)] pt-3">
          Clear photos without focal findings are labeled{' '}
          <strong className="text-[var(--ink-primary)]">No obvious visible skin concern</strong>,
          and atypical/out-of-scope patterns are labeled{' '}
          <strong className="text-[var(--ink-primary)]">Other / unclear visual pattern</strong>.
          Hard-coded safety rules independently flag bleeding, fever, spreading warmth/swelling,
          face/lip swelling, painful blistering, sensitive anatomy, ABCDE spot traits, or OTC
          steroid cream use.
        </p>
      </div>
    </details>
  );
}
