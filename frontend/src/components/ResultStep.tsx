import {
  AlertOctagon,
  AlertTriangle,
  Bookmark,
  Check,
  CheckCircle2,
  ClipboardCopy,
  Clock,
  Download,
  Info,
  RotateCcw,
  Share2,
  SlidersHorizontal,
} from 'lucide-react';
import { useEffect, useId, useMemo, useRef, useState } from 'react';
import type { CopyBundle } from '../lib/i18n';
import { formatDoctorSummary } from '../lib/summaryFormat';
import type { SkinTriageResult, UserContext } from '../types';
import type { SelectedPhotoItem } from './ConsentCaptureStep';

interface ResultStepProps {
  copy: CopyBundle;
  result: SkinTriageResult;
  context: UserContext;
  photos: SelectedPhotoItem[];
  onEditContext: () => void;
  onStartOver: () => void;
  onRetakePhoto: () => void;
  onSaveLocal: () => Promise<void>;
  savedLocal: boolean;
}

const QUALITY_STATUS_LABELS: Record<SkinTriageResult['image_quality']['status'], string> = {
  acceptable: 'Good',
  retake_recommended: 'Retake Suggested',
  rejected: 'Too Low',
};

const LIGHTING_LABELS: Record<SkinTriageResult['image_quality']['lighting'], string> = {
  adequate: 'Adequate',
  too_dark: 'Too Dark',
  overexposed: 'Overexposed',
  uneven_glare: 'Uneven Glare',
};

const FOCUS_LABELS: Record<SkinTriageResult['image_quality']['focus'], string> = {
  sharp: 'Sharp',
  slightly_soft: 'Slightly Soft',
  blurry: 'Blurry',
};

const URGENCY_META: Record<
  SkinTriageResult['urgency_level'],
  { label: string; alertClass: string; icon: 'urgent' | 'prompt' | 'routine' | 'self' }
> = {
  urgent_medical_care: {
    label: 'Seek urgent in-person medical care',
    alertClass: 'dc-alert-danger',
    icon: 'urgent',
  },
  prompt_dermatologist: {
    label: 'Arrange a prompt dermatologist review',
    alertClass: 'dc-alert-warn',
    icon: 'prompt',
  },
  routine_dermatologist: {
    label: 'Consider a routine dermatologist visit',
    alertClass: 'dc-alert-ok',
    icon: 'routine',
  },
  self_care_observation: {
    label: 'Low-urgency visual pattern — continue monitoring',
    alertClass: 'dc-alert-ok',
    icon: 'self',
  },
};

function legacyCopy(text: string): boolean {
  const previousFocus = document.activeElement as HTMLElement | null;
  const field = Object.assign(document.createElement('textarea'), { value: text });
  field.setAttribute('readonly', '');
  field.style.cssText = 'position:fixed;inset-block-start:0;opacity:0';
  document.body.append(field);
  field.select();
  try {
    return document.execCommand('copy');
  } finally {
    field.remove();
    previousFocus?.focus({ preventScroll: true });
  }
}

export function ResultStep({
  copy,
  result,
  context,
  photos,
  onEditContext,
  onStartOver,
  onRetakePhoto,
  onSaveLocal,
  savedLocal,
}: ResultStepProps) {
  const headingId = useId();
  const summaryId = useId();
  const copyBtnRef = useRef<HTMLButtonElement | null>(null);
  const tipRef = useRef<HTMLSpanElement | null>(null);
  const timerRef = useRef<number | null>(null);
  const lastAnnouncedRef = useRef<string>('');
  const [copiedVisual, setCopiedVisual] = useState(false);

  const summaryText = useMemo(
    () => formatDoctorSummary(result, context),
    [result, context],
  );

  const canShare =
    typeof navigator !== 'undefined' && typeof navigator.share === 'function';

  useEffect(() => {
    const report = (button: HTMLElement, ok: boolean) => {
      const tip = tipRef.current;
      if (!tip) return;
      if (timerRef.current !== null) window.clearTimeout(timerRef.current);
      button.removeAttribute('data-copied');
      button.removeAttribute('data-failed');
      let message = ok ? 'Copied' : 'Copy failed';
      if (message === lastAnnouncedRef.current) message += '\u00A0';
      lastAnnouncedRef.current = message;
      tip.textContent = '';
      void button.offsetWidth;
      button.setAttribute(ok ? 'data-copied' : 'data-failed', '');
      setCopiedVisual(ok);
      requestAnimationFrame(() => {
        tip.textContent = message;
      });
      timerRef.current = window.setTimeout(() => {
        button.removeAttribute('data-copied');
        button.removeAttribute('data-failed');
        tip.textContent = '';
        setCopiedVisual(false);
      }, 2200);
    };

    const doCopy = async (button: HTMLElement, target: HTMLElement) => {
      const text =
        target instanceof HTMLTextAreaElement || target instanceof HTMLInputElement
          ? target.value
          : target.innerText.trim();
      if (!text) return;
      try {
        await navigator.clipboard.writeText(text);
        report(button, true);
      } catch {
        report(button, legacyCopy(text));
      }
    };

    if ('CommandEvent' in window) {
      const onCommand = (event: Event) => {
        const cmdEvent = event as Event & {
          command?: string;
          source?: HTMLElement;
        };
        if (
          cmdEvent.command === '--copy' &&
          cmdEvent.source === copyBtnRef.current &&
          event.target instanceof HTMLElement
        ) {
          void doCopy(cmdEvent.source, event.target);
        }
      };
      document.addEventListener('command', onCommand, true);
      return () => {
        document.removeEventListener('command', onCommand, true);
        if (timerRef.current !== null) window.clearTimeout(timerRef.current);
      };
    }

    const onClick = (event: MouseEvent) => {
      if (event.defaultPrevented) return;
      const targetEl = event.target as HTMLElement | null;
      const button = targetEl?.closest('button[command="--copy"]') as HTMLElement | null;
      if (!button || button !== copyBtnRef.current) return;
      const targetId = button.getAttribute('commandfor');
      const target = targetId ? document.getElementById(targetId) : null;
      if (target) void doCopy(button, target);
    };
    document.addEventListener('click', onClick);
    return () => {
      document.removeEventListener('click', onClick);
      if (timerRef.current !== null) window.clearTimeout(timerRef.current);
    };
  }, []);

  const handleShare = async () => {
    try {
      await navigator.share({
        title: 'DermaCortex Skin Observation Summary',
        text: summaryText,
      });
    } catch {
      // User dismissed share sheet — no error needed.
    }
  };

  const handleDownload = () => {
    const blob = new Blob([summaryText], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `dermacortex-summary-${result.meta.request_id}.txt`;
    document.body.append(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  };

  const urgency = URGENCY_META[result.urgency_level];
  const isRejected = result.image_quality.status === 'rejected';
  const isRetake = result.image_quality.status === 'retake_recommended';

  return (
    <div className="result-grid-container space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2.5">
        <h2
          id={headingId}
          tabIndex={-1}
          className="step-heading font-semibold text-[var(--ink-primary)] focus:outline-none"
        >
          {copy.summaryTitle}
        </h2>
        <div className="flex items-center gap-2">
          <span
            aria-label="Response time"
            className="inline-flex items-center gap-1.5 rounded-md border border-[var(--border-soft)] bg-[var(--surface-card)] px-3 py-1 text-xs font-medium text-[var(--ink-secondary)] tabular-nums"
          >
            <Clock className="h-3.5 w-3.5 text-[var(--ink-primary)]" aria-hidden="true" />
            {`${(result.meta.total_latency_ms / 1000).toFixed(1)}s`}
          </span>
          <button
            type="button"
            onClick={onStartOver}
            className="no-print dc-btn-secondary inline-flex items-center gap-1.5 px-3 py-1 text-xs font-medium"
          >
            <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
            <span>{copy.newCheckBtn}</span>
          </button>
        </div>
      </div>

      {/* Urgency Banner */}
      <div
        role="region"
        aria-label="Follow-up urgency"
        className={`rounded-md p-5 ${urgency.alertClass}`}
      >
        <div className="flex items-start gap-3">
          {urgency.icon === 'urgent' ? (
            <AlertOctagon
              className="mt-0.5 h-5 w-5 shrink-0"
              style={{ color: 'var(--danger-icon)' }}
              aria-hidden="true"
            />
          ) : urgency.icon === 'prompt' ? (
            <AlertTriangle
              className="mt-0.5 h-5 w-5 shrink-0"
              style={{ color: 'var(--warn-icon)' }}
              aria-hidden="true"
            />
          ) : urgency.icon === 'routine' ? (
            <Info
              className="mt-0.5 h-5 w-5 shrink-0 text-[var(--ink-primary)]"
              aria-hidden="true"
            />
          ) : (
            <CheckCircle2
              className="mt-0.5 h-5 w-5 shrink-0"
              style={{ color: 'var(--ok-icon)' }}
              aria-hidden="true"
            />
          )}
          <div>
            <p className="text-base font-semibold tracking-tight">{urgency.label}</p>
            {result.urgency_level === 'urgent_medical_care' && (
              <p className="mt-1.5 text-sm font-semibold">{copy.emergencyIndia}</p>
            )}
            {result.red_flags_detected.length > 0 && (
              <ul className="mt-2 space-y-1.5 text-sm">
                {result.red_flags_detected.map((flag) => (
                  <li key={flag.flag_id}>
                    <strong>{flag.label}:</strong> {flag.action_note}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      </div>

      {/* Reviewed Photo Thumbnails + Quality Strip */}
      <div className="flex flex-wrap items-center gap-3">
        {photos.length > 0 && (
          <div className="flex items-center gap-2">
            {photos.map((photo, idx) => (
              <img
                key={photo.id}
                src={photo.previewUrl}
                alt={`Reviewed photo ${idx + 1}`}
                className="h-14 w-14 rounded-md border border-[var(--border-subtle)] object-cover"
              />
            ))}
          </div>
        )}
        <div className="flex flex-wrap gap-2 text-xs font-medium uppercase tracking-wider text-[var(--ink-secondary)]">
          <span className="rounded-md border border-[var(--border-soft)] bg-[var(--surface-card)] px-2.5 py-1">
            Quality:{' '}
            <strong className="text-[var(--ink-primary)]">
              {QUALITY_STATUS_LABELS[result.image_quality.status]}
            </strong>
          </span>
          <span className="rounded-md border border-[var(--border-soft)] bg-[var(--surface-card)] px-2.5 py-1">
            Light:{' '}
            <strong className="text-[var(--ink-primary)]">
              {LIGHTING_LABELS[result.image_quality.lighting]}
            </strong>
          </span>
          <span className="rounded-md border border-[var(--border-soft)] bg-[var(--surface-card)] px-2.5 py-1">
            Focus:{' '}
            <strong className="text-[var(--ink-primary)]">
              {FOCUS_LABELS[result.image_quality.focus]}
            </strong>
          </span>
          {result.image_quality.metrics?.exif_stripped && (
            <span className="rounded-md border border-[var(--border-soft)] bg-[var(--surface-elevated)] px-2.5 py-1 text-[var(--ink-primary)]">
              EXIF Stripped
            </span>
          )}
        </div>
      </div>

      {/* Image Quality Alert */}
      {(isRejected || isRetake) && (
        <div className="dc-alert-warn rounded-md p-4 text-sm">
          <p className="font-semibold">
            {isRejected
              ? 'Photo quality too low for visual considerations'
              : 'Consider retaking in brighter, even light'}
          </p>
          {result.image_quality.issues.length > 0 && (
            <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs">
              {result.image_quality.issues.map((issue, idx) => (
                <li key={idx}>{issue}</li>
              ))}
            </ul>
          )}
          {result.image_quality.retake_tips.length > 0 && (
            <p className="mt-2 text-xs">
              Tip: {result.image_quality.retake_tips.join(' ')}
            </p>
          )}
          <button
            type="button"
            onClick={onRetakePhoto}
            className="dc-btn-primary mt-3 px-4 py-2 text-xs font-semibold uppercase tracking-wider"
          >
            Retake Photo
          </button>
        </div>
      )}

      {/* Main Responsive Content Grid */}
      <div className="result-two-col grid grid-cols-1 gap-4">
        {result.possible_conditions.length > 0 && (
          <section className="dc-card p-5">
            <h3 className="text-xs font-semibold uppercase tracking-[0.12em] text-[var(--ink-secondary)]">
              {result.possible_conditions.length === 1
                ? 'Closest Visual Match'
                : 'Close Visual Matches'}
            </h3>
            <p className="mt-1 text-xs text-[var(--ink-secondary)]">
              {result.possible_conditions.length === 1
                ? 'Single clear lead pattern — relative match score, not a clinical probability or diagnosis.'
                : 'Multiple patterns fell within a narrow score gap — relative match scores, not clinical probabilities or diagnoses.'}
            </p>
            <ol className="mt-4 space-y-3">
              {result.possible_conditions.map((cond, index) => {
                const showNumbers = result.possible_conditions.length > 1;
                const scorePct =
                  typeof cond.confidence_score === 'number' && cond.confidence_score > 0
                    ? Math.round(cond.confidence_score * 100)
                    : null;
                return (
                  <li
                    key={cond.category_id}
                    className="rounded-md border border-[var(--border-soft)] bg-[var(--surface-elevated)] p-4"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <p className="text-sm font-semibold text-[var(--ink-primary)] tabular-nums">
                        {showNumbers ? `0${index + 1} · ` : ''}
                        {cond.display_label}
                      </p>
                      <div className="inline-flex items-center gap-2 text-xs font-medium uppercase tracking-wider text-[var(--ink-secondary)] tabular-nums">
                        {scorePct !== null ? (
                          <>
                            <span
                              className="h-1.5 w-14 overflow-hidden bg-[var(--border-soft)]"
                              aria-hidden="true"
                            >
                              <span
                                className="block h-full bg-[var(--ink-primary)]"
                                style={{ width: `${Math.min(100, Math.max(8, scorePct))}%` }}
                              />
                            </span>
                            <span>{scorePct}%</span>
                          </>
                        ) : (
                          <>
                            <span className="inline-flex gap-0.5" aria-hidden="true">
                              <span className="h-1.5 w-4 bg-[var(--ink-primary)]" />
                              <span
                                className={`h-1.5 w-4 ${
                                  cond.confidence_tier === 'moderate'
                                    ? 'bg-[var(--ink-primary)]'
                                    : 'bg-[var(--border-subtle)]'
                                }`}
                              />
                            </span>
                            <span>{cond.confidence_tier}</span>
                          </>
                        )}
                      </div>
                    </div>
                    <p className="mt-2 text-xs leading-relaxed text-[var(--ink-secondary)]">
                      {cond.rationale}
                    </p>
                  </li>
                );
              })}
            </ol>
          </section>
        )}

        <div className="space-y-4">
          {/* Objective Visual Observations */}
          <section className="dc-card p-5">
            <h3 className="text-xs font-semibold uppercase tracking-[0.12em] text-[var(--ink-secondary)]">
              Objective Visual Markers
            </h3>
            <dl className="result-meta-grid mt-3 grid grid-cols-1 gap-3.5 text-sm">
              {result.visual_features.visible_body_region &&
                result.visual_features.visible_body_region !== 'unclear' && (
                  <div>
                    <dt className="text-xs font-medium uppercase tracking-wider text-[var(--ink-secondary)]">
                      Visible Region
                    </dt>
                    <dd className="mt-1 capitalize text-[var(--ink-primary)]">
                      {result.visual_features.visible_body_region.replace(/_/g, ' ')}
                    </dd>
                  </div>
                )}
              <div>
                <dt className="text-xs font-medium uppercase tracking-wider text-[var(--ink-secondary)]">
                  Morphology
                </dt>
                <dd className="mt-1 text-[var(--ink-primary)]">
                  {result.visual_features.morphology}
                </dd>
              </div>
              <div>
                <dt className="text-xs font-medium uppercase tracking-wider text-[var(--ink-secondary)]">
                  Border
                </dt>
                <dd className="mt-1 text-[var(--ink-primary)]">
                  {result.visual_features.border}
                </dd>
              </div>
              <div>
                <dt className="text-xs font-medium uppercase tracking-wider text-[var(--ink-secondary)]">
                  Color vs. Baseline
                </dt>
                <dd className="mt-1 text-[var(--ink-primary)]">
                  {result.visual_features.color_relative_to_skin}
                </dd>
              </div>
              <div>
                <dt className="text-xs font-medium uppercase tracking-wider text-[var(--ink-secondary)]">
                  Scaling / Crust
                </dt>
                <dd className="mt-1 text-[var(--ink-primary)]">
                  {result.visual_features.scaling_or_crust}
                </dd>
              </div>
              <div>
                <dt className="text-xs font-medium uppercase tracking-wider text-[var(--ink-secondary)]">
                  Distribution
                </dt>
                <dd className="mt-1 text-[var(--ink-primary)]">
                  {result.visual_features.distribution}
                </dd>
              </div>
            </dl>
          </section>

          {/* Interactive Questions Checklist + Next Steps */}
          <section className="dc-card p-5">
            <h3 className="text-xs font-semibold uppercase tracking-[0.12em] text-[var(--ink-secondary)]">
              Questions for Your Dermatologist
            </h3>
            <ul className="mt-3 space-y-2 text-sm text-[var(--ink-primary)]">
              {result.questions_for_doctor.map((q, idx) => (
                <li key={idx}>
                  <label className="flex cursor-pointer items-start gap-2.5 rounded-md border border-[var(--border-soft)] bg-[var(--surface-elevated)] px-3 py-2.5">
                    <input type="checkbox" className="mt-1 shrink-0" />
                    <span>{q}</span>
                  </label>
                </li>
              ))}
            </ul>

            {result.next_steps.length > 0 && (
              <>
                <h3 className="mt-5 text-xs font-semibold uppercase tracking-[0.12em] text-[var(--ink-secondary)]">
                  Practical Next Steps
                </h3>
                <ul className="mt-2 list-disc space-y-1.5 pl-5 text-xs leading-relaxed text-[var(--ink-secondary)]">
                  {result.next_steps.map((step, idx) => (
                    <li key={idx}>{step}</li>
                  ))}
                </ul>
              </>
            )}
          </section>
        </div>
      </div>

      {/* Hidden text node backing Invoker Command copy button */}
      <pre id={summaryId} className="visually-hidden">
        {summaryText}
      </pre>

      {/* Primary Action Bar */}
      <div className="no-print space-y-2.5">
        <div className="flex flex-col items-stretch gap-2.5 sm:flex-row">
          <button
            ref={copyBtnRef}
            type="button"
            className="copy-button dc-btn-primary inline-flex w-full items-center justify-center gap-2 px-5 py-3.5 text-sm font-semibold uppercase tracking-[0.06em] sm:flex-[2]"
            {...({ command: '--copy', commandfor: summaryId } as Record<string, string>)}
          >
            {copiedVisual ? (
              <Check className="h-4 w-4 shrink-0" aria-hidden="true" />
            ) : (
              <ClipboardCopy className="h-4 w-4 shrink-0" aria-hidden="true" />
            )}
            <span>{copy.copyBtn}</span>
          </button>

          {canShare && (
            <button
              type="button"
              onClick={() => {
                void handleShare();
              }}
              className="dc-btn-secondary inline-flex items-center justify-center gap-2 px-4 py-3.5 text-sm font-medium sm:flex-1"
            >
              <Share2 className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span>{copy.shareBtn}</span>
            </button>
          )}

          <button
            type="button"
            onClick={handleDownload}
            className="dc-btn-secondary inline-flex items-center justify-center gap-2 px-4 py-3.5 text-sm font-medium sm:flex-1"
          >
            <Download className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{copy.saveTxtBtn}</span>
          </button>
        </div>
        <span
          ref={tipRef}
          role="status"
          data-visible={copiedVisual ? 'true' : 'false'}
          className="block min-h-[1rem] text-center text-xs font-medium text-[var(--ink-primary)]"
        />

        <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
          <button
            type="button"
            onClick={onEditContext}
            className="dc-btn-secondary inline-flex items-center justify-center gap-2 px-4 py-3 text-sm font-medium"
          >
            <SlidersHorizontal className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{copy.editContextBtn}</span>
          </button>

          <button
            type="button"
            disabled={savedLocal}
            onClick={() => {
              void onSaveLocal();
            }}
            className={`dc-btn-secondary inline-flex items-center justify-center gap-2 px-4 py-3 text-sm font-medium ${
              savedLocal ? 'opacity-70' : ''
            }`}
          >
            {savedLocal ? (
              <Check className="h-4 w-4 shrink-0" aria-hidden="true" />
            ) : (
              <Bookmark className="h-4 w-4 shrink-0" aria-hidden="true" />
            )}
            <span>{savedLocal ? copy.savedLocalBadge : copy.saveLocalBtn}</span>
          </button>

          <button
            type="button"
            onClick={onStartOver}
            className="dc-btn-secondary inline-flex items-center justify-center gap-2 px-4 py-3 text-sm font-medium"
          >
            <RotateCcw className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{copy.newCheckBtn}</span>
          </button>
        </div>
      </div>

      <p className="rounded-md border border-[var(--border-soft)] bg-[var(--surface-card)] px-4 py-3 text-xs leading-relaxed text-[var(--ink-secondary)]">
        {result.positioning_notice}
      </p>
    </div>
  );
}
