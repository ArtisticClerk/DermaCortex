import { AlertTriangle, ArrowLeft, ChevronDown, ChevronRight } from 'lucide-react';
import { useId } from 'react';
import type { CopyBundle } from '../lib/i18n';
import {
  ABCDE_OPTIONS,
  AGE_BAND_OPTIONS,
  DURATION_OPTIONS,
  EXPOSURE_OPTIONS,
  LOCATION_OPTIONS,
  PRIOR_TREATMENT_OPTIONS,
  SYMPTOM_OPTIONS,
  type AbcdeFlag,
  type AgeBand,
  type BodyLocationChip,
  type DurationChip,
  type ExposureChip,
  type PriorTreatmentChip,
  type SymptomChip,
  type UserContext,
} from '../types';
import type { SelectedPhotoItem } from './ConsentCaptureStep';

interface ContextChipsStepProps {
  copy: CopyBundle;
  context: UserContext;
  photos: SelectedPhotoItem[];
  onChange: (next: UserContext) => void;
  onBack: () => void;
  onAnalyze: () => void;
}

export function ContextChipsStep({
  copy,
  context,
  photos,
  onChange,
  onBack,
  onAnalyze,
}: ContextChipsStepProps) {
  const headingId = useId();
  const noteId = useId();
  const optionalFilledCount =
    (context.age_band !== 'unspecified' ? 1 : 0) +
    context.prior_treatments.length +
    context.exposures.length +
    (context.free_text_note.trim() ? 1 : 0);

  const toggleSymptom = (value: SymptomChip) => {
    const current = new Set(context.symptoms);
    if (value === 'no_symptoms') {
      onChange({ ...context, symptoms: current.has('no_symptoms') ? [] : ['no_symptoms'] });
      return;
    }
    current.delete('no_symptoms');
    if (current.has(value)) current.delete(value);
    else if (current.size < 8) current.add(value);
    onChange({ ...context, symptoms: Array.from(current) });
  };

  const toggleTreatment = (value: PriorTreatmentChip) => {
    const current = new Set(context.prior_treatments);
    if (value === 'none') {
      onChange({ ...context, prior_treatments: current.has('none') ? [] : ['none'] });
      return;
    }
    current.delete('none');
    if (current.has(value)) current.delete(value);
    else if (current.size < 6) current.add(value);
    onChange({ ...context, prior_treatments: Array.from(current) });
  };

  const toggleExposure = (value: ExposureChip) => {
    const current = new Set(context.exposures);
    if (current.has(value)) current.delete(value);
    else if (current.size < 6) current.add(value);
    onChange({ ...context, exposures: Array.from(current) });
  };

  const toggleAbcde = (value: AbcdeFlag) => {
    const current = new Set(context.abcde_flags);
    if (current.has(value)) current.delete(value);
    else current.add(value);
    onChange({ ...context, abcde_flags: Array.from(current) });
  };

  const handleLocation = (loc: BodyLocationChip, highRisk?: boolean) => {
    onChange({
      ...context,
      body_location: loc,
      high_risk_zone: Boolean(highRisk),
    });
  };

  const handleSubmit = (event: React.FormEvent) => {
    event.preventDefault();
    onAnalyze();
  };

  return (
    <form onSubmit={handleSubmit} aria-labelledby={headingId} className="space-y-4">
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        {/* Left thumbnail summary on iPad/desktop */}
        <aside className="dc-card hidden p-5 lg:col-span-4 lg:flex lg:flex-col lg:justify-between">
          <div>
            <p className="text-xs font-semibold uppercase tracking-[0.12em] text-[var(--ink-secondary)]">
              Case Summary
            </p>
            {photos[0] && (
              <div className="preview-frame mt-3 overflow-hidden rounded-md border border-[var(--border-soft)]">
                <img
                  src={photos[0].previewUrl}
                  alt="Selected photo preview"
                  className="h-full w-full object-contain"
                />
              </div>
            )}
            <dl className="mt-4 divide-y divide-[var(--border-soft)] text-xs">
              <div className="flex justify-between gap-2 py-2.5">
                <dt className="text-[var(--ink-secondary)]">Duration</dt>
                <dd className="font-medium text-[var(--ink-primary)]">
                  {DURATION_OPTIONS.find((d) => d.value === context.duration)?.label}
                </dd>
              </div>
              <div className="flex justify-between gap-2 py-2.5">
                <dt className="text-[var(--ink-secondary)]">Location</dt>
                <dd className="font-medium text-[var(--ink-primary)]">
                  {LOCATION_OPTIONS.find((l) => l.value === context.body_location)?.label}
                </dd>
              </div>
              <div className="flex justify-between gap-2 py-2.5">
                <dt className="text-[var(--ink-secondary)]">Symptoms</dt>
                <dd className="font-medium text-[var(--ink-primary)] tabular-nums">
                  {context.symptoms.length || 'None'}
                </dd>
              </div>
            </dl>
          </div>
          <p className="mt-4 border-t border-[var(--border-soft)] pt-3 text-xs leading-relaxed text-[var(--ink-secondary)]">
            Sensitive anatomy, ABCDE spot traits, OTC steroid use, and amber symptoms trigger
            deterministic safety notes independent of the vision model.
          </p>
        </aside>

        {/* Right: Structured intake chips */}
        <section className="dc-card p-5 lg:col-span-8">
          <h2
            id={headingId}
            tabIndex={-1}
            className="step-heading font-semibold text-[var(--ink-primary)] focus:outline-none"
          >
            {copy.contextTitle}
          </h2>
          <p className="mt-1.5 text-sm text-[var(--ink-secondary)]">{copy.contextLead}</p>

          <fieldset className="mt-5">
            <legend className="mb-2 text-xs font-semibold uppercase tracking-[0.12em] text-[var(--ink-secondary)]">
              01 · Duration
            </legend>
            <div className="flex flex-wrap gap-2">
              {DURATION_OPTIONS.map((opt) => {
                const checked = context.duration === opt.value;
                return (
                  <label
                    key={opt.value}
                    className={`inline-flex cursor-pointer items-center rounded-md border px-3.5 py-2 text-sm font-medium transition ${
                      checked
                        ? 'border-[var(--chip-active-bg)] bg-[var(--chip-active-bg)] text-[var(--chip-active-ink)]'
                        : 'border-[var(--border-subtle)] bg-[var(--surface-elevated)] text-[var(--ink-primary)] hover:bg-[var(--surface-muted)]'
                    }`}
                  >
                    <input
                      type="radio"
                      name="duration"
                      value={opt.value}
                      checked={checked}
                      onChange={() =>
                        onChange({ ...context, duration: opt.value as DurationChip })
                      }
                      className="sr-only"
                    />
                    <span>{opt.label}</span>
                  </label>
                );
              })}
            </div>
          </fieldset>

          <fieldset className="mt-5">
            <legend className="mb-2 text-xs font-semibold uppercase tracking-[0.12em] text-[var(--ink-secondary)]">
              02 · Body Location
            </legend>
            <div className="flex flex-wrap gap-2">
              {LOCATION_OPTIONS.map((opt) => {
                const checked = context.body_location === opt.value;
                const cls = checked
                  ? opt.highRisk
                    ? 'dc-alert-warn'
                    : 'border-[var(--chip-active-bg)] bg-[var(--chip-active-bg)] text-[var(--chip-active-ink)]'
                  : 'border-[var(--border-subtle)] bg-[var(--surface-elevated)] text-[var(--ink-primary)] hover:bg-[var(--surface-muted)]';
                return (
                  <label
                    key={opt.value}
                    className={`inline-flex cursor-pointer items-center gap-1.5 rounded-md border px-3.5 py-2 text-sm font-medium transition ${cls}`}
                  >
                    <input
                      type="radio"
                      name="body_location"
                      value={opt.value}
                      checked={checked}
                      onChange={() => handleLocation(opt.value, opt.highRisk)}
                      className="sr-only"
                    />
                    {opt.highRisk && (
                      <AlertTriangle
                        className="h-3.5 w-3.5 shrink-0"
                        style={{ color: checked ? 'var(--warn-icon)' : 'var(--ink-secondary)' }}
                        aria-hidden="true"
                      />
                    )}
                    <span>{opt.label}</span>
                  </label>
                );
              })}
            </div>
          </fieldset>

          <fieldset className="mt-5">
            <legend className="mb-2 text-xs font-semibold uppercase tracking-[0.12em] text-[var(--ink-secondary)]">
              03 · Symptoms
            </legend>
            <div className="flex flex-wrap gap-2">
              {SYMPTOM_OPTIONS.map((opt) => {
                const checked = context.symptoms.includes(opt.value);
                const cls = checked
                  ? opt.urgentHint
                    ? 'dc-alert-warn'
                    : 'border-[var(--chip-active-bg)] bg-[var(--chip-active-bg)] text-[var(--chip-active-ink)]'
                  : 'border-[var(--border-subtle)] bg-[var(--surface-elevated)] text-[var(--ink-primary)] hover:bg-[var(--surface-muted)]';
                return (
                  <label
                    key={opt.value}
                    className={`inline-flex cursor-pointer items-center gap-1.5 rounded-md border px-3.5 py-2 text-sm font-medium transition ${cls}`}
                  >
                    <input
                      type="checkbox"
                      name="symptoms"
                      value={opt.value}
                      checked={checked}
                      onChange={() => toggleSymptom(opt.value)}
                      className="sr-only"
                    />
                    {opt.urgentHint && (
                      <AlertTriangle
                        className="h-3.5 w-3.5 shrink-0"
                        style={{ color: checked ? 'var(--warn-icon)' : 'var(--ink-secondary)' }}
                        aria-hidden="true"
                      />
                    )}
                    <span>{opt.label}</span>
                  </label>
                );
              })}
            </div>
          </fieldset>

          <fieldset className="mt-5 space-y-2.5 border-t border-[var(--border-soft)] pt-5">
            <legend className="mb-1 text-xs font-semibold uppercase tracking-[0.12em] text-[var(--ink-secondary)]">
              04 · Key Changes
            </legend>
            <label className="flex cursor-pointer items-center justify-between gap-3 rounded-md border border-[var(--border-soft)] bg-[var(--surface-elevated)] px-4 py-3 text-sm font-medium text-[var(--ink-primary)]">
              <span>Spreading or growing noticeably?</span>
              <input
                type="checkbox"
                name="spreading"
                checked={context.spreading}
                onChange={(e) => onChange({ ...context, spreading: e.target.checked })}
                {...({ switch: '' } as Record<string, string>)}
              />
            </label>
            <label className="flex cursor-pointer items-center justify-between gap-3 rounded-md border border-[var(--border-soft)] bg-[var(--surface-elevated)] px-4 py-3 text-sm font-medium text-[var(--ink-primary)]">
              <span>New or changing dark spot / mole?</span>
              <input
                type="checkbox"
                name="is_new_or_changing_spot"
                checked={context.is_new_or_changing_spot}
                onChange={(e) =>
                  onChange({
                    ...context,
                    is_new_or_changing_spot: e.target.checked,
                    abcde_flags: e.target.checked ? context.abcde_flags : [],
                  })
                }
                {...({ switch: '' } as Record<string, string>)}
              />
            </label>

            {/* 5-item ABCDE Checklist shown dynamically when changing-spot switch is ON */}
            {context.is_new_or_changing_spot && (
              <div className="dc-alert-warn rounded-md p-4">
                <p className="text-xs font-semibold uppercase tracking-[0.1em]">
                  ABCDE Spot Checklist (Optional — added to doctor summary)
                </p>
                <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2">
                  {ABCDE_OPTIONS.map((item) => {
                    const checked = context.abcde_flags.includes(item.value);
                    return (
                      <label
                        key={item.value}
                        className="flex cursor-pointer items-start gap-2.5 rounded-md border border-[var(--border-subtle)] bg-[var(--surface-card)] px-3 py-2 text-xs text-[var(--ink-primary)]"
                      >
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() => toggleAbcde(item.value)}
                          className="mt-0.5 shrink-0"
                        />
                        <span>
                          <strong className="block">{item.label}</strong>
                          <span className="text-[var(--ink-secondary)]">{item.hint}</span>
                        </span>
                      </label>
                    );
                  })}
                </div>
              </div>
            )}
          </fieldset>

          {/* Collapsible Secondary History Disclosure (keeps mobile happy-path fast) */}
          <details className="group mt-5 overflow-hidden rounded-md border border-[var(--border-soft)] bg-[var(--surface-elevated)]">
            <summary className="flex cursor-pointer list-none items-center justify-between gap-3 px-4 py-3 text-xs font-semibold uppercase tracking-[0.1em] text-[var(--ink-primary)] transition hover:bg-[var(--surface-muted)]">
              <span>More History (Optional — Improves Accuracy)</span>
              <span className="inline-flex shrink-0 items-center gap-2 text-[var(--ink-secondary)] tabular-nums">
                <span>
                  {optionalFilledCount > 0 ? `${optionalFilledCount} added` : 'Optional'}
                </span>
                <ChevronDown
                  className="h-4 w-4 transition-transform group-open:rotate-180"
                  aria-hidden="true"
                />
              </span>
            </summary>

            <div className="space-y-5 border-t border-[var(--border-soft)] bg-[var(--surface-card)] p-4">
              <fieldset>
                <legend className="mb-2 text-xs font-semibold uppercase tracking-[0.12em] text-[var(--ink-secondary)]">
                  Age Band
                </legend>
                <div className="flex flex-wrap gap-2">
                  {AGE_BAND_OPTIONS.map((opt) => {
                    const checked = context.age_band === opt.value;
                    return (
                      <label
                        key={opt.value}
                        className={`inline-flex cursor-pointer items-center rounded-md border px-3.5 py-2 text-sm font-medium transition ${
                          checked
                            ? 'border-[var(--chip-active-bg)] bg-[var(--chip-active-bg)] text-[var(--chip-active-ink)]'
                            : 'border-[var(--border-subtle)] bg-[var(--surface-elevated)] text-[var(--ink-primary)] hover:bg-[var(--surface-muted)]'
                        }`}
                      >
                        <input
                          type="radio"
                          name="age_band"
                          value={opt.value}
                          checked={checked}
                          onChange={() => onChange({ ...context, age_band: opt.value as AgeBand })}
                          className="sr-only"
                        />
                        <span>{opt.label}</span>
                      </label>
                    );
                  })}
                </div>
              </fieldset>

              <fieldset>
                <legend className="mb-2 text-xs font-semibold uppercase tracking-[0.12em] text-[var(--ink-secondary)]">
                  Treatments Already Tried
                </legend>
                <div className="flex flex-wrap gap-2">
                  {PRIOR_TREATMENT_OPTIONS.map((opt) => {
                    const checked = context.prior_treatments.includes(opt.value);
                    const cls = checked
                      ? opt.caution
                        ? 'dc-alert-warn'
                        : 'border-[var(--chip-active-bg)] bg-[var(--chip-active-bg)] text-[var(--chip-active-ink)]'
                      : 'border-[var(--border-subtle)] bg-[var(--surface-elevated)] text-[var(--ink-primary)] hover:bg-[var(--surface-muted)]';
                    return (
                      <label
                        key={opt.value}
                        className={`inline-flex cursor-pointer items-center gap-1.5 rounded-md border px-3.5 py-2 text-sm font-medium transition ${cls}`}
                      >
                        <input
                          type="checkbox"
                          name="prior_treatments"
                          value={opt.value}
                          checked={checked}
                          onChange={() => toggleTreatment(opt.value)}
                          className="sr-only"
                        />
                        {opt.caution && (
                          <AlertTriangle
                            className="h-3.5 w-3.5 shrink-0"
                            style={{ color: checked ? 'var(--warn-icon)' : 'var(--ink-secondary)' }}
                            aria-hidden="true"
                          />
                        )}
                        <span>{opt.label}</span>
                      </label>
                    );
                  })}
                </div>
                {context.prior_treatments.includes('otc_steroid_cream') && (
                  <p className="mt-2 text-xs text-[var(--ink-secondary)]">
                    Note: OTC steroid creams can temporarily fade redness and mask fungal ringworm
                    (<em>tinea incognito</em>) — mention this clearly to your doctor.
                  </p>
                )}
              </fieldset>

              <fieldset>
                <legend className="mb-2 text-xs font-semibold uppercase tracking-[0.12em] text-[var(--ink-secondary)]">
                  Recent Exposures / Triggers
                </legend>
                <div className="flex flex-wrap gap-2">
                  {EXPOSURE_OPTIONS.map((opt) => {
                    const checked = context.exposures.includes(opt.value);
                    return (
                      <label
                        key={opt.value}
                        className={`inline-flex cursor-pointer items-center rounded-md border px-3.5 py-2 text-sm font-medium transition ${
                          checked
                            ? 'border-[var(--chip-active-bg)] bg-[var(--chip-active-bg)] text-[var(--chip-active-ink)]'
                            : 'border-[var(--border-subtle)] bg-[var(--surface-elevated)] text-[var(--ink-primary)] hover:bg-[var(--surface-muted)]'
                        }`}
                      >
                        <input
                          type="checkbox"
                          name="exposures"
                          value={opt.value}
                          checked={checked}
                          onChange={() => toggleExposure(opt.value)}
                          className="sr-only"
                        />
                        <span>{opt.label}</span>
                      </label>
                    );
                  })}
                </div>
              </fieldset>

              <div>
                <label
                  htmlFor={noteId}
                  className="mb-1.5 block text-xs font-semibold uppercase tracking-[0.12em] text-[var(--ink-secondary)]"
                >
                  Short Note (avoid names / phone numbers)
                </label>
                <textarea
                  id={noteId}
                  rows={2}
                  maxLength={280}
                  value={context.free_text_note}
                  onChange={(e) => onChange({ ...context, free_text_note: e.target.value })}
                  placeholder="e.g., Started 4 days ago after a new laundry detergent..."
                  className="w-full rounded-md border border-[var(--border-subtle)] bg-[var(--surface-elevated)] px-3.5 py-2.5 text-sm text-[var(--ink-primary)] placeholder:text-[var(--ink-secondary)]"
                />
                <p className="mt-1 text-right text-xs text-[var(--ink-secondary)] tabular-nums">
                  {context.free_text_note.length} / 280
                </p>
              </div>
            </div>
          </details>

          <div className="mt-6 flex flex-col gap-3 sm:flex-row">
            <button
              type="button"
              onClick={onBack}
              enterKeyHint="previous"
              className="dc-btn-secondary inline-flex items-center justify-center gap-2 px-4 py-3.5 text-sm font-medium sm:flex-1"
            >
              <ArrowLeft className="h-4 w-4" aria-hidden="true" />
              <span>{copy.backBtn}</span>
            </button>
            <button
              type="submit"
              enterKeyHint="done"
              className="dc-btn-primary inline-flex items-center justify-center gap-2 px-5 py-3.5 text-base font-semibold uppercase tracking-[0.06em] sm:flex-[2]"
            >
              <span>{copy.runAnalysisBtn}</span>
              <ChevronRight className="h-5 w-5 shrink-0" aria-hidden="true" />
            </button>
          </div>
        </section>
      </div>
    </form>
  );
}
