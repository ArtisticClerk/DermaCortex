import {
  AlertTriangle,
  ArrowLeft,
  Check,
  ChevronRight,
  SkipForward,
  Sparkles,
} from 'lucide-react';
import { useEffect, useId, useRef, useState } from 'react';
import type { CopyBundle } from '../lib/i18n';
import {
  ABCDE_OPTIONS,
  AGE_BAND_OPTIONS,
  DURATION_OPTIONS,
  EXPOSURE_OPTIONS,
  HISTORY_TRAIT_OPTIONS,
  LATERALITY_OPTIONS,
  LOCATION_OPTIONS,
  OTHER_SITES_OPTIONS,
  PRIOR_TREATMENT_OPTIONS,
  SYMPTOM_OPTIONS,
  type AbcdeFlag,
  type AgeBand,
  type BodyLocationChip,
  type DurationChip,
  type ExposureChip,
  type HistoryTrait,
  type OtherSitesChip,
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

type QuizCardId =
  | 'duration'
  | 'location'
  | 'hand_foot_tiebreaker'
  | 'symptoms'
  | 'changes'
  | 'age'
  | 'treatments'
  | 'exposures';

const TIEBREAKER_LOCATIONS = new Set<BodyLocationChip>([
  'arms_or_hands',
  'legs_or_feet',
  'palms_or_soles',
  'nails',
]);

interface QuizCardMeta {
  id: QuizCardId;
  shortLabel: string;
  question: string;
  hint: string;
  autoAdvance: boolean;
  optional: boolean;
}

const TIEBREAKER_CARD: QuizCardMeta = {
  id: 'hand_foot_tiebreaker',
  shortLabel: 'Clues',
  question: 'A few quick clues to separate eczema vs. psoriasis',
  hint: 'Optional — helps distinguish overlapping hand/foot rashes.',
  autoAdvance: false,
  optional: true,
};

const BASE_QUIZ_CARDS: QuizCardMeta[] = [
  {
    id: 'duration',
    shortLabel: 'Duration',
    question: 'How long has this been visible?',
    hint: 'Pick one to continue — or skip if you are not sure.',
    autoAdvance: true,
    optional: true,
  },
  {
    id: 'location',
    shortLabel: 'Area',
    question: 'Where on your body is it?',
    hint: 'Sensitive zones trigger extra dermatologist safety checks.',
    autoAdvance: true,
    optional: true,
  },
  {
    id: 'symptoms',
    shortLabel: 'Feel',
    question: 'How does it feel right now?',
    hint: 'Select all that apply — amber icons flag urgent signs.',
    autoAdvance: false,
    optional: true,
  },
  {
    id: 'changes',
    shortLabel: 'Changes',
    question: 'Has it been spreading or changing?',
    hint: 'Toggle anything you have noticed recently.',
    autoAdvance: false,
    optional: true,
  },
  {
    id: 'age',
    shortLabel: 'Age',
    question: 'Which age range applies?',
    hint: 'Helps weigh common skin patterns safely.',
    autoAdvance: true,
    optional: true,
  },
  {
    id: 'treatments',
    shortLabel: 'Tried',
    question: 'Have you already tried anything on it?',
    hint: 'Mentioning steroid creams helps avoid masked patterns.',
    autoAdvance: false,
    optional: true,
  },
  {
    id: 'exposures',
    shortLabel: 'Triggers',
    question: 'Any recent triggers or a quick note?',
    hint: 'Final step — skip straight to analysis anytime.',
    autoAdvance: false,
    optional: true,
  },
];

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
  const questionHeadingRef = useRef<HTMLHeadingElement | null>(null);
  const advanceTimerRef = useRef<number | null>(null);
  const [cardIndex, setCardIndex] = useState(0);
  const [answeredIds, setAnsweredIds] = useState<Set<QuizCardId>>(() => new Set());

  const showTiebreaker = TIEBREAKER_LOCATIONS.has(context.body_location);
  const quizCards: QuizCardMeta[] = showTiebreaker
    ? [
        BASE_QUIZ_CARDS[0]!,
        BASE_QUIZ_CARDS[1]!,
        TIEBREAKER_CARD,
        ...BASE_QUIZ_CARDS.slice(2),
      ]
    : BASE_QUIZ_CARDS;

  const safeIndex = Math.min(cardIndex, quizCards.length - 1);
  const currentCard = quizCards[safeIndex] ?? quizCards[0]!;
  const isFirst = safeIndex === 0;
  const isLast = safeIndex === quizCards.length - 1;

  // Clean up pending auto-advance timer on unmount
  useEffect(() => {
    return () => {
      if (advanceTimerRef.current !== null) {
        window.clearTimeout(advanceTimerRef.current);
      }
    };
  }, []);

  // Move focus to each new question heading cleanly for screen readers (skip initial mount)
  const mountedRef = useRef(false);
  useEffect(() => {
    if (!mountedRef.current) {
      mountedRef.current = true;
      return;
    }
    questionHeadingRef.current?.focus({ preventScroll: true });
  }, [cardIndex]);

  const markAnswered = (id: QuizCardId) => {
    setAnsweredIds((prev) => {
      if (prev.has(id)) return prev;
      const next = new Set(prev);
      next.add(id);
      return next;
    });
  };

  const goToCard = (nextIdx: number) => {
    if (advanceTimerRef.current !== null) {
      window.clearTimeout(advanceTimerRef.current);
      advanceTimerRef.current = null;
    }
    const clamped = Math.max(0, Math.min(quizCards.length - 1, nextIdx));
    setCardIndex(clamped);
  };

  const scheduleAutoAdvance = () => {
    if (isLast) return;
    if (advanceTimerRef.current !== null) {
      window.clearTimeout(advanceTimerRef.current);
    }
    advanceTimerRef.current = window.setTimeout(() => {
      setCardIndex((prev) => Math.min(quizCards.length - 1, prev + 1));
      advanceTimerRef.current = null;
    }, 220);
  };

  const handleBack = () => {
    if (isFirst) onBack();
    else goToCard(cardIndex - 1);
  };

  const handleSkip = () => {
    if (isLast) {
      onAnalyze();
    } else {
      goToCard(cardIndex + 1);
    }
  };

  const handleNext = () => {
    if (isLast) {
      onAnalyze();
    } else {
      goToCard(cardIndex + 1);
    }
  };

  const toggleSymptom = (value: SymptomChip) => {
    markAnswered('symptoms');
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
    markAnswered('treatments');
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
    markAnswered('exposures');
    const current = new Set(context.exposures);
    if (current.has(value)) current.delete(value);
    else if (current.size < 7) current.add(value);
    onChange({ ...context, exposures: Array.from(current) });
  };

  const toggleOtherSite = (value: OtherSitesChip) => {
    markAnswered('hand_foot_tiebreaker');
    const current = new Set(context.other_affected_sites);
    if (value === 'none_other') {
      onChange({
        ...context,
        other_affected_sites: current.has('none_other') ? [] : ['none_other'],
      });
      return;
    }
    current.delete('none_other');
    if (current.has(value)) current.delete(value);
    else current.add(value);
    onChange({ ...context, other_affected_sites: Array.from(current) });
  };

  const toggleHistoryTrait = (value: HistoryTrait) => {
    markAnswered('hand_foot_tiebreaker');
    const current = new Set(context.personal_or_family_history);
    if (value === 'unsure') {
      onChange({
        ...context,
        personal_or_family_history: current.has('unsure') ? [] : ['unsure'],
      });
      return;
    }
    current.delete('unsure');
    if (current.has(value)) current.delete(value);
    else current.add(value);
    onChange({ ...context, personal_or_family_history: Array.from(current) });
  };

  const toggleAbcde = (value: AbcdeFlag) => {
    markAnswered('changes');
    const current = new Set(context.abcde_flags);
    if (current.has(value)) current.delete(value);
    else current.add(value);
    onChange({ ...context, abcde_flags: Array.from(current) });
  };

  const handleLocation = (loc: BodyLocationChip, highRisk?: boolean, viaPointer = false) => {
    markAnswered('location');
    onChange({
      ...context,
      body_location: loc,
      high_risk_zone: Boolean(highRisk),
    });
    if (viaPointer) scheduleAutoAdvance();
  };

  const handleDuration = (value: DurationChip, viaPointer = false) => {
    markAnswered('duration');
    onChange({ ...context, duration: value });
    if (viaPointer) scheduleAutoAdvance();
  };

  const handleAge = (value: AgeBand, viaPointer = false) => {
    markAnswered('age');
    onChange({ ...context, age_band: value });
    if (viaPointer) scheduleAutoAdvance();
  };

  const handleSubmit = (event: React.FormEvent) => {
    event.preventDefault();
    handleNext();
  };

  const completedCount = answeredIds.size;
  const clarityPct = Math.min(100, Math.round((completedCount / quizCards.length) * 100));
  const clarityLabel =
    completedCount === 0
      ? 'Optional — skip anytime'
      : completedCount <= 2
        ? 'Getting started'
        : completedCount <= 4
          ? 'Solid context'
          : completedCount < quizCards.length
            ? 'High detail'
            : 'Complete profile';

  const durationLabel = DURATION_OPTIONS.find((d) => d.value === context.duration)?.label;
  const locationLabel = LOCATION_OPTIONS.find((l) => l.value === context.body_location)?.label;

  return (
    <form onSubmit={handleSubmit} aria-labelledby={headingId} className="space-y-4">
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        {/* Desktop Left Sidebar: Live Photo + Context Clarity Summary */}
        <aside className="dc-card hidden p-5 lg:col-span-4 lg:flex lg:flex-col lg:justify-between">
          <div>
            <div className="flex items-center justify-between gap-2">
              <p className="text-xs font-semibold uppercase tracking-[0.12em] text-[var(--ink-secondary)]">
                Skin Profile
              </p>
              <span className="inline-flex items-center gap-1 rounded-md border border-[var(--border-soft)] bg-[var(--surface-elevated)] px-2 py-0.5 text-xs font-medium text-[var(--ink-primary)] tabular-nums">
                <Sparkles className="h-3 w-3 shrink-0" aria-hidden="true" />
                {clarityPct}%
              </span>
            </div>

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
              <div className="flex justify-between gap-2 py-2">
                <dt className="text-[var(--ink-secondary)]">Duration</dt>
                <dd className="font-medium text-[var(--ink-primary)]">
                  {answeredIds.has('duration') ? durationLabel : 'Skipped / default'}
                </dd>
              </div>
              <div className="flex justify-between gap-2 py-2">
                <dt className="text-[var(--ink-secondary)]">Location</dt>
                <dd className="font-medium text-[var(--ink-primary)]">
                  {answeredIds.has('location') ? locationLabel : 'Skipped / default'}
                </dd>
              </div>
              <div className="flex justify-between gap-2 py-2">
                <dt className="text-[var(--ink-secondary)]">Symptoms</dt>
                <dd className="font-medium text-[var(--ink-primary)] tabular-nums">
                  {context.symptoms.length || 'None'}
                </dd>
              </div>
              <div className="flex justify-between gap-2 py-2">
                <dt className="text-[var(--ink-secondary)]">Tried</dt>
                <dd className="font-medium text-[var(--ink-primary)] tabular-nums">
                  {context.prior_treatments.length || 'None'}
                </dd>
              </div>
              <div className="flex justify-between gap-2 py-2">
                <dt className="text-[var(--ink-secondary)]">Triggers</dt>
                <dd className="font-medium text-[var(--ink-primary)] tabular-nums">
                  {context.exposures.length || 'None'}
                </dd>
              </div>
            </dl>
          </div>

          <p className="mt-4 border-t border-[var(--border-soft)] pt-3 text-xs leading-relaxed text-[var(--ink-secondary)]">
            Every card is optional. Skip what you don&apos;t know or jump straight to analysis
            anytime.
          </p>
        </aside>

        {/* Main Interactive Lovi-style Single-Question Deck */}
        <section className="dc-card flex flex-col justify-between p-5 sm:p-6 lg:col-span-8">
          <div>
            {/* Top Deck Bar: Screen-reader title + Step counter + Skip All */}
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <h2 id={headingId} className="sr-only">
                  {copy.contextTitle}
                </h2>
                <span className="text-xs font-semibold uppercase tracking-[0.12em] text-[var(--ink-primary)] tabular-nums">
                  {String(safeIndex + 1).padStart(2, '0')} / {String(quizCards.length).padStart(2, '0')} ·{' '}
                  {currentCard.shortLabel}
                </span>
                <span className="hidden rounded-md border border-[var(--border-soft)] bg-[var(--surface-elevated)] px-2 py-0.5 text-xs text-[var(--ink-secondary)] sm:inline-flex">
                  {clarityLabel}
                </span>
              </div>

              <button
                type="button"
                onClick={onAnalyze}
                className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs font-semibold text-[var(--ink-secondary)] underline underline-offset-4 transition hover:text-[var(--ink-primary)]"
              >
                <span>Skip all &amp; analyze</span>
                <SkipForward className="h-3.5 w-3.5" aria-hidden="true" />
              </button>
            </div>

            {/* Interactive Segmented Progress Dots (jump to any card!) */}
            <div
              role="group"
              aria-label="Context questions progress"
              className="mt-3 grid gap-1.5"
              style={{ gridTemplateColumns: `repeat(${quizCards.length}, minmax(0, 1fr))` }}
            >
              {quizCards.map((card, idx) => {
                const active = idx === safeIndex;
                const done = answeredIds.has(card.id);
                return (
                  <button
                    key={card.id}
                    type="button"
                    onClick={() => goToCard(idx)}
                    aria-label={`Question ${idx + 1}: ${card.shortLabel}${done ? ' (answered)' : ''}`}
                    aria-current={active ? 'step' : undefined}
                    className="group py-1.5 focus-visible:outline-none"
                    style={{ minBlockSize: '20px', minInlineSize: '0px' }}
                  >
                    <span
                      className={`block h-1.5 w-full transition-all ${
                        active
                          ? 'bg-[var(--ink-primary)]'
                          : done
                            ? 'bg-[var(--ink-primary)] opacity-50'
                            : 'bg-[var(--border-soft)] group-hover:bg-[var(--border-subtle)]'
                      }`}
                    />
                  </button>
                );
              })}
            </div>

            {/* Mobile Clarity Indicator */}
            <div className="mt-2 flex items-center justify-between text-xs text-[var(--ink-secondary)] sm:hidden">
              <span>{clarityLabel}</span>
              <span className="inline-flex items-center gap-1 font-medium text-[var(--ink-primary)] tabular-nums">
                <Sparkles className="h-3 w-3 shrink-0" aria-hidden="true" />
                {completedCount}/{quizCards.length} answered
              </span>
            </div>

            {/* Active Animated Question Card */}
            <div key={currentCard.id} className="dc-quiz-card-enter mt-5">
              <h3
                ref={questionHeadingRef}
                tabIndex={-1}
                className="step-heading font-semibold text-[var(--ink-primary)] focus:outline-none"
              >
                {currentCard.question}
              </h3>
              <p className="mt-1.5 text-sm text-[var(--ink-secondary)]">{currentCard.hint}</p>

              {/* Card 1: Duration */}
              {currentCard.id === 'duration' && (
                <fieldset className="mt-5">
                  <legend className="visually-hidden">Duration</legend>
                  <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                    {DURATION_OPTIONS.map((opt) => {
                      const checked = context.duration === opt.value && answeredIds.has('duration');
                      return (
                        <label
                          key={opt.value}
                          onClick={() => handleDuration(opt.value, true)}
                          className={`dc-quiz-tile flex cursor-pointer items-center justify-between gap-3 rounded-md border px-4 py-3.5 text-sm font-medium transition ${
                            checked
                              ? 'border-[var(--chip-active-bg)] bg-[var(--chip-active-bg)] text-[var(--chip-active-ink)]'
                              : 'border-[var(--border-subtle)] bg-[var(--surface-elevated)] text-[var(--ink-primary)] hover:bg-[var(--surface-muted)]'
                          }`}
                        >
                          <input
                            type="radio"
                            name="duration"
                            value={opt.value}
                            checked={context.duration === opt.value}
                            onChange={() => handleDuration(opt.value, false)}
                            className="sr-only"
                          />
                          <span>{opt.label}</span>
                          {checked ? (
                            <Check className="h-4 w-4 shrink-0" aria-hidden="true" />
                          ) : (
                            <ChevronRight className="h-4 w-4 shrink-0 opacity-45" aria-hidden="true" />
                          )}
                        </label>
                      );
                    })}
                  </div>
                </fieldset>
              )}

              {/* Card 2: Body Location */}
              {currentCard.id === 'location' && (
                <fieldset className="mt-5">
                  <legend className="visually-hidden">Body Location</legend>
                  <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3">
                    {LOCATION_OPTIONS.map((opt) => {
                      const checked =
                        context.body_location === opt.value && answeredIds.has('location');
                      const cls = checked
                        ? opt.highRisk
                          ? 'dc-alert-warn'
                          : 'border-[var(--chip-active-bg)] bg-[var(--chip-active-bg)] text-[var(--chip-active-ink)]'
                        : 'border-[var(--border-subtle)] bg-[var(--surface-elevated)] text-[var(--ink-primary)] hover:bg-[var(--surface-muted)]';
                      return (
                        <label
                          key={opt.value}
                          onClick={() => handleLocation(opt.value, opt.highRisk, true)}
                          className={`dc-quiz-tile flex cursor-pointer items-center justify-between gap-2 rounded-md border px-3.5 py-3 text-sm font-medium transition ${cls}`}
                        >
                          <input
                            type="radio"
                            name="body_location"
                            value={opt.value}
                            checked={context.body_location === opt.value}
                            onChange={() => handleLocation(opt.value, opt.highRisk, false)}
                            className="sr-only"
                          />
                          <span className="flex items-center gap-1.5">
                            {opt.highRisk && (
                              <AlertTriangle
                                className="h-3.5 w-3.5 shrink-0"
                                style={{
                                  color: checked ? 'var(--warn-icon)' : 'var(--ink-secondary)',
                                }}
                                aria-hidden="true"
                              />
                            )}
                            <span>{opt.label}</span>
                          </span>
                          {checked && <Check className="h-4 w-4 shrink-0" aria-hidden="true" />}
                        </label>
                      );
                    })}
                  </div>
                </fieldset>
              )}

              {/* Conditional Card: Hand/Foot Eczema vs Psoriasis Tie-Breaker */}
              {currentCard.id === 'hand_foot_tiebreaker' && (
                <div className="mt-5 space-y-5">
                  <fieldset>
                    <legend className="mb-2 text-xs font-semibold uppercase tracking-[0.12em] text-[var(--ink-secondary)]">
                      Any other areas affected?
                    </legend>
                    <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                      {OTHER_SITES_OPTIONS.map((opt) => {
                        const checked = context.other_affected_sites.includes(opt.value);
                        return (
                          <label
                            key={opt.value}
                            className={`dc-quiz-tile flex cursor-pointer items-center justify-between gap-2 rounded-md border px-4 py-3 text-sm font-medium transition ${
                              checked
                                ? 'border-[var(--chip-active-bg)] bg-[var(--chip-active-bg)] text-[var(--chip-active-ink)]'
                                : 'border-[var(--border-subtle)] bg-[var(--surface-elevated)] text-[var(--ink-primary)] hover:bg-[var(--surface-muted)]'
                            }`}
                          >
                            <input
                              type="checkbox"
                              name="other_affected_sites"
                              value={opt.value}
                              checked={checked}
                              onChange={() => toggleOtherSite(opt.value)}
                              className="sr-only"
                            />
                            <span>{opt.label}</span>
                            {checked && <Check className="h-4 w-4 shrink-0" aria-hidden="true" />}
                          </label>
                        );
                      })}
                    </div>
                  </fieldset>

                  <fieldset>
                    <legend className="mb-2 text-xs font-semibold uppercase tracking-[0.12em] text-[var(--ink-secondary)]">
                      Personal or family skin history?
                    </legend>
                    <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
                      {HISTORY_TRAIT_OPTIONS.map((opt) => {
                        const checked = context.personal_or_family_history.includes(opt.value);
                        return (
                          <label
                            key={opt.value}
                            className={`dc-quiz-tile flex cursor-pointer items-center justify-between gap-2 rounded-md border px-3.5 py-3 text-sm font-medium transition ${
                              checked
                                ? 'border-[var(--chip-active-bg)] bg-[var(--chip-active-bg)] text-[var(--chip-active-ink)]'
                                : 'border-[var(--border-subtle)] bg-[var(--surface-elevated)] text-[var(--ink-primary)] hover:bg-[var(--surface-muted)]'
                            }`}
                          >
                            <input
                              type="checkbox"
                              name="personal_or_family_history"
                              value={opt.value}
                              checked={checked}
                              onChange={() => toggleHistoryTrait(opt.value)}
                              className="sr-only"
                            />
                            <span>{opt.label}</span>
                            {checked && <Check className="h-4 w-4 shrink-0" aria-hidden="true" />}
                          </label>
                        );
                      })}
                    </div>
                  </fieldset>

                  <label className="flex cursor-pointer items-center justify-between gap-3 rounded-md border border-[var(--border-subtle)] bg-[var(--surface-elevated)] px-4 py-3.5 text-sm font-medium text-[var(--ink-primary)] transition hover:bg-[var(--surface-muted)]">
                    <span>Frequent handwashing, detergents, or wet work?</span>
                    <input
                      type="checkbox"
                      checked={context.exposures.includes('frequent_handwashing_wet_work')}
                      onChange={() => {
                        markAnswered('hand_foot_tiebreaker');
                        toggleExposure('frequent_handwashing_wet_work');
                      }}
                      {...({ switch: '' } as Record<string, string>)}
                    />
                  </label>
                </div>
              )}

              {/* Card 3: Symptoms */}
              {currentCard.id === 'symptoms' && (
                <div className="mt-5 space-y-4">
                  <fieldset>
                    <legend className="visually-hidden">Symptoms</legend>
                    <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3">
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
                            className={`dc-quiz-tile flex cursor-pointer items-center justify-between gap-2 rounded-md border px-3.5 py-3 text-sm font-medium transition ${cls}`}
                          >
                            <input
                              type="checkbox"
                              name="symptoms"
                              value={opt.value}
                              checked={checked}
                              onChange={() => toggleSymptom(opt.value)}
                              className="sr-only"
                            />
                            <span className="flex items-center gap-1.5">
                              {opt.urgentHint && (
                                <AlertTriangle
                                  className="h-3.5 w-3.5 shrink-0"
                                  style={{
                                    color: checked ? 'var(--warn-icon)' : 'var(--ink-secondary)',
                                  }}
                                  aria-hidden="true"
                                />
                              )}
                              <span>{opt.label}</span>
                            </span>
                            {checked && <Check className="h-4 w-4 shrink-0" aria-hidden="true" />}
                          </label>
                        );
                      })}
                    </div>
                  </fieldset>

                  <div className="space-y-2.5 border-t border-[var(--border-soft)] pt-4">
                    <label className="flex cursor-pointer items-center justify-between gap-3 rounded-md border border-[var(--border-subtle)] bg-[var(--surface-elevated)] px-4 py-3 text-sm font-medium text-[var(--ink-primary)] transition hover:bg-[var(--surface-muted)]">
                      <span>Do bumps fade or move within 24 hours?</span>
                      <input
                        type="checkbox"
                        name="bumps_fade_within_24h"
                        checked={context.bumps_fade_within_24h}
                        onChange={(e) => {
                          markAnswered('symptoms');
                          onChange({ ...context, bumps_fade_within_24h: e.target.checked });
                        }}
                        {...({ switch: '' } as Record<string, string>)}
                      />
                    </label>
                    <label className="flex cursor-pointer items-center justify-between gap-3 rounded-md border border-[var(--border-subtle)] bg-[var(--surface-elevated)] px-4 py-3 text-sm font-medium text-[var(--ink-primary)] transition hover:bg-[var(--surface-muted)]">
                      <span>Is itching noticeably worse at night?</span>
                      <input
                        type="checkbox"
                        name="itch_worse_at_night"
                        checked={context.itch_worse_at_night}
                        onChange={(e) => {
                          markAnswered('symptoms');
                          onChange({ ...context, itch_worse_at_night: e.target.checked });
                        }}
                        {...({ switch: '' } as Record<string, string>)}
                      />
                    </label>
                  </div>
                </div>
              )}

              {/* Card 4: Key Changes + Symmetry + ABCDE */}
              {currentCard.id === 'changes' && (
                <div className="mt-5 space-y-4">
                  <fieldset className="space-y-3">
                    <legend className="visually-hidden">Key Changes</legend>
                    <label className="flex cursor-pointer items-center justify-between gap-3 rounded-md border border-[var(--border-subtle)] bg-[var(--surface-elevated)] px-4 py-4 text-sm font-medium text-[var(--ink-primary)] transition hover:bg-[var(--surface-muted)]">
                      <span>Spreading or growing noticeably?</span>
                      <input
                        type="checkbox"
                        name="spreading"
                        checked={context.spreading}
                        onChange={(e) => {
                          markAnswered('changes');
                          onChange({ ...context, spreading: e.target.checked });
                        }}
                        {...({ switch: '' } as Record<string, string>)}
                      />
                    </label>
                    <label className="flex cursor-pointer items-center justify-between gap-3 rounded-md border border-[var(--border-subtle)] bg-[var(--surface-elevated)] px-4 py-4 text-sm font-medium text-[var(--ink-primary)] transition hover:bg-[var(--surface-muted)]">
                      <span>New or changing dark spot / mole?</span>
                      <input
                        type="checkbox"
                        name="is_new_or_changing_spot"
                        checked={context.is_new_or_changing_spot}
                        onChange={(e) => {
                          markAnswered('changes');
                          onChange({
                            ...context,
                            is_new_or_changing_spot: e.target.checked,
                            abcde_flags: e.target.checked ? context.abcde_flags : [],
                          });
                        }}
                        {...({ switch: '' } as Record<string, string>)}
                      />
                    </label>
                  </fieldset>

                  <fieldset className="border-t border-[var(--border-soft)] pt-4">
                    <legend className="mb-2 text-xs font-semibold uppercase tracking-[0.12em] text-[var(--ink-secondary)]">
                      One side or both sides? (Optional)
                    </legend>
                    <div className="grid grid-cols-3 gap-2">
                      {LATERALITY_OPTIONS.map((opt) => {
                        const checked = context.laterality === opt.value;
                        return (
                          <label
                            key={opt.value}
                            className={`dc-quiz-tile flex cursor-pointer items-center justify-center rounded-md border px-3 py-2.5 text-center text-xs font-medium transition sm:text-sm ${
                              checked
                                ? 'border-[var(--chip-active-bg)] bg-[var(--chip-active-bg)] text-[var(--chip-active-ink)]'
                                : 'border-[var(--border-subtle)] bg-[var(--surface-elevated)] text-[var(--ink-primary)] hover:bg-[var(--surface-muted)]'
                            }`}
                          >
                            <input
                              type="radio"
                              name="laterality"
                              value={opt.value}
                              checked={checked}
                              onChange={() => {
                                markAnswered('changes');
                                onChange({ ...context, laterality: opt.value });
                              }}
                              className="sr-only"
                            />
                            <span>{opt.label}</span>
                          </label>
                        );
                      })}
                    </div>
                  </fieldset>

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
                              className="flex cursor-pointer items-start gap-2.5 rounded-md border border-[var(--border-subtle)] bg-[var(--surface-card)] px-3 py-2.5 text-xs text-[var(--ink-primary)]"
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
                </div>
              )}

              {/* Card 5: Age Band */}
              {currentCard.id === 'age' && (
                <fieldset className="mt-5">
                  <legend className="visually-hidden">Age Band</legend>
                  <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3">
                    {AGE_BAND_OPTIONS.map((opt) => {
                      const checked = context.age_band === opt.value && answeredIds.has('age');
                      return (
                        <label
                          key={opt.value}
                          onClick={() => handleAge(opt.value, true)}
                          className={`dc-quiz-tile flex cursor-pointer items-center justify-between gap-2 rounded-md border px-4 py-3.5 text-sm font-medium transition ${
                            checked
                              ? 'border-[var(--chip-active-bg)] bg-[var(--chip-active-bg)] text-[var(--chip-active-ink)]'
                              : 'border-[var(--border-subtle)] bg-[var(--surface-elevated)] text-[var(--ink-primary)] hover:bg-[var(--surface-muted)]'
                          }`}
                        >
                          <input
                            type="radio"
                            name="age_band"
                            value={opt.value}
                            checked={context.age_band === opt.value}
                            onChange={() => handleAge(opt.value, false)}
                            className="sr-only"
                          />
                          <span>{opt.label}</span>
                          {checked && <Check className="h-4 w-4 shrink-0" aria-hidden="true" />}
                        </label>
                      );
                    })}
                  </div>
                </fieldset>
              )}

              {/* Card 6: Treatments Already Tried */}
              {currentCard.id === 'treatments' && (
                <fieldset className="mt-5">
                  <legend className="visually-hidden">Treatments Already Tried</legend>
                  <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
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
                          className={`dc-quiz-tile flex cursor-pointer items-center justify-between gap-2 rounded-md border px-4 py-3.5 text-sm font-medium transition ${cls}`}
                        >
                          <input
                            type="checkbox"
                            name="prior_treatments"
                            value={opt.value}
                            checked={checked}
                            onChange={() => toggleTreatment(opt.value)}
                            className="sr-only"
                          />
                          <span className="flex items-center gap-1.5">
                            {opt.caution && (
                              <AlertTriangle
                                className="h-3.5 w-3.5 shrink-0"
                                style={{
                                  color: checked ? 'var(--warn-icon)' : 'var(--ink-secondary)',
                                }}
                                aria-hidden="true"
                              />
                            )}
                            <span>{opt.label}</span>
                          </span>
                          {checked && <Check className="h-4 w-4 shrink-0" aria-hidden="true" />}
                        </label>
                      );
                    })}
                  </div>
                  {context.prior_treatments.includes('otc_steroid_cream') && (
                    <p className="mt-3 rounded-md border border-[var(--border-soft)] bg-[var(--surface-elevated)] px-3.5 py-2.5 text-xs leading-relaxed text-[var(--ink-secondary)]">
                      Good catch — OTC steroid creams can temporarily fade redness and mask fungal
                      ringworm (<em>tinea incognito</em>). We&apos;ll highlight this in your summary.
                    </p>
                  )}
                </fieldset>
              )}

              {/* Card 7: Exposures + Optional Short Note */}
              {currentCard.id === 'exposures' && (
                <div className="mt-5 space-y-5">
                  <fieldset>
                    <legend className="visually-hidden">Recent Exposures / Triggers</legend>
                    <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                      {EXPOSURE_OPTIONS.map((opt) => {
                        const checked = context.exposures.includes(opt.value);
                        return (
                          <label
                            key={opt.value}
                            className={`dc-quiz-tile flex cursor-pointer items-center justify-between gap-2 rounded-md border px-4 py-3 text-sm font-medium transition ${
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
                            {checked && <Check className="h-4 w-4 shrink-0" aria-hidden="true" />}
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
                      Short Note (Optional — avoid names / phone numbers)
                    </label>
                    <textarea
                      id={noteId}
                      rows={2}
                      maxLength={280}
                      value={context.free_text_note}
                      onChange={(e) => {
                        if (e.target.value.trim()) markAnswered('exposures');
                        onChange({ ...context, free_text_note: e.target.value });
                      }}
                      placeholder="e.g., Started 4 days ago after a new laundry detergent..."
                      className="w-full rounded-md border border-[var(--border-subtle)] bg-[var(--surface-elevated)] px-3.5 py-2.5 text-sm text-[var(--ink-primary)] placeholder:text-[var(--ink-secondary)]"
                    />
                    <p className="mt-1 text-right text-xs text-[var(--ink-secondary)] tabular-nums">
                      {context.free_text_note.length} / 280
                    </p>
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* Card Navigation Footer: Back / Skip / Next or Run Analysis */}
          <div className="mt-7 flex flex-col gap-2.5 border-t border-[var(--border-soft)] pt-4 sm:flex-row sm:items-center">
            <button
              type="button"
              onClick={handleBack}
              enterKeyHint="previous"
              className="dc-btn-secondary inline-flex items-center justify-center gap-2 px-4 py-3 text-sm font-medium sm:min-w-[6.5rem]"
            >
              <ArrowLeft className="h-4 w-4" aria-hidden="true" />
              <span>{copy.backBtn}</span>
            </button>

            <button
              type="button"
              onClick={handleSkip}
              className="dc-btn-secondary inline-flex items-center justify-center gap-1.5 px-4 py-3 text-sm font-medium sm:flex-1"
            >
              <span>{isLast ? 'Skip & Analyze' : 'Skip'}</span>
              <SkipForward className="h-4 w-4 opacity-75" aria-hidden="true" />
            </button>

            <button
              type="submit"
              enterKeyHint={isLast ? 'done' : 'next'}
              className="dc-btn-primary inline-flex items-center justify-center gap-2 px-5 py-3 text-sm font-semibold uppercase tracking-[0.06em] sm:flex-[1.6]"
            >
              <span>{isLast ? copy.runAnalysisBtn : 'Next'}</span>
              <ChevronRight className="h-4 w-4 shrink-0" aria-hidden="true" />
            </button>
          </div>
        </section>
      </div>
    </form>
  );
}
