interface StepProgressProps {
  currentStep: 1 | 2 | 3 | 4;
  labels: [string, string, string, string];
}

export function StepProgress({ currentStep, labels }: StepProgressProps) {
  return (
    <nav aria-label="Flow progress" className="mb-3.5">
      <div className="mb-2 flex items-center justify-between gap-2 text-xs uppercase tracking-[0.1em] text-[var(--ink-secondary)]">
        <label
          htmlFor="flow-progress"
          className="font-semibold text-[var(--ink-primary)] tabular-nums"
        >
          0{currentStep} / 04 · {labels[currentStep - 1]}
        </label>
        <ol className="hidden items-center gap-5 sm:flex tabular-nums">
          {labels.map((label, idx) => {
            const step = (idx + 1) as 1 | 2 | 3 | 4;
            return (
              <li
                key={label}
                aria-current={step === currentStep ? 'step' : undefined}
                className={
                  step === currentStep
                    ? 'font-semibold text-[var(--ink-primary)]'
                    : step < currentStep
                      ? 'text-[var(--ink-primary)] opacity-75'
                      : 'text-[var(--ink-secondary)] opacity-65'
                }
              >
                0{step} {label}
              </li>
            );
          })}
        </ol>
      </div>
      <progress
        id="flow-progress"
        className="step-progress"
        max={4}
        value={currentStep}
      />
    </nav>
  );
}
