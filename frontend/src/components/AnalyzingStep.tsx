import { ScanEye, ShieldCheck } from 'lucide-react';
import { useId } from 'react';
import type { CopyBundle } from '../lib/i18n';

interface AnalyzingStepProps {
  copy: CopyBundle;
  stageLabel: string;
}

export function AnalyzingStep({ copy, stageLabel }: AnalyzingStepProps) {
  const headingId = useId();
  const progressId = useId();

  return (
    <section
      aria-labelledby={headingId}
      className="dc-card mx-auto max-w-xl p-6 sm:p-8"
    >
      <p className="text-xs font-semibold uppercase tracking-[0.12em] text-[var(--ink-secondary)]">
        Processing
      </p>
      <h2
        id={headingId}
        tabIndex={-1}
        className="step-heading mt-2 font-semibold text-[var(--ink-primary)] focus:outline-none"
      >
        {copy.analyzingTitle}
      </h2>
      <p className="mt-2 text-sm leading-relaxed text-[var(--ink-secondary)]">
        Running the two-tier Standard pipeline with deterministic safety screening.
      </p>

      <div className="mt-6">
        <label htmlFor={progressId} className="sr-only">
          Analysis in progress
        </label>
        <progress id={progressId} className="step-progress" />
      </div>

      <p role="status" className="mt-3 text-sm font-medium text-[var(--ink-primary)]">
        {stageLabel}
      </p>

      <ol className="mt-6 divide-y divide-[var(--border-soft)] border-y border-[var(--border-soft)] text-xs text-[var(--ink-secondary)]">
        <li className="flex items-center gap-3 py-3">
          <ScanEye className="h-4 w-4 shrink-0 text-[var(--ink-primary)]" aria-hidden="true" />
          <span>Step 01 · Lighting, glare, focus &amp; objective visual markers</span>
        </li>
        <li className="flex items-center gap-3 py-3">
          <ShieldCheck className="h-4 w-4 shrink-0 text-[var(--ink-primary)]" aria-hidden="true" />
          <span>Step 02 · Context fusion, non-diagnostic guardrails &amp; red-flag checks</span>
        </li>
      </ol>

      <p className="mt-4 text-xs text-[var(--ink-secondary)]">
        Processed strictly in memory with EXIF stripped — discarded immediately afterward.
      </p>
    </section>
  );
}
