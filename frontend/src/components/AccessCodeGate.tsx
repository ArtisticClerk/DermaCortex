import { Eye, EyeOff, Lock } from 'lucide-react';
import { useId, useState } from 'react';
import { BrandMark } from './BrandMark';
import { ThemeToggle } from './ThemeToggle';

interface AccessCodeGateProps {
  initialError?: string | null;
  onUnlock: (code: string) => Promise<void>;
}

export function AccessCodeGate({ initialError = null, onUnlock }: AccessCodeGateProps) {
  const inputId = useId();
  const errorId = useId();
  const [code, setCode] = useState('');
  const [showCode, setShowCode] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(initialError);

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    const trimmed = code.trim();
    if (!trimmed) {
      setError('Please enter the demo access code.');
      document.getElementById(inputId)?.focus();
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      await onUnlock(trimmed);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : 'Could not verify access code. Please retry.',
      );
      document.getElementById(inputId)?.focus();
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="app-shell flex min-h-[100dvh] flex-col">
      <header className="flex items-center justify-between gap-2 border-b border-[var(--border-soft)] pb-3">
        <div className="inline-flex items-center gap-2.5 text-[var(--ink-primary)]">
          <BrandMark className="h-8 w-8 shrink-0" />
          <span className="leading-none">
            <span className="block text-sm font-semibold uppercase tracking-[0.16em]">
              DermaCortex
            </span>
            <span className="mt-0.5 block text-xs text-[var(--ink-secondary)]">
              Visual Skin Observations
            </span>
          </span>
        </div>
        <ThemeToggle />
      </header>

      <main className="flex flex-1 items-center justify-center py-10">
        <form
          onSubmit={(e) => {
            void handleSubmit(e);
          }}
          className="dc-card w-full max-w-md space-y-5 p-6 sm:p-7"
          noValidate
        >
          <div className="flex items-start gap-3">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-md border border-[var(--border-soft)] bg-[var(--surface-elevated)] text-[var(--ink-primary)]">
              <Lock className="h-5 w-5" aria-hidden="true" />
            </div>
            <div>
              <h1 className="text-lg font-semibold text-[var(--ink-primary)]">
                Private Demo Access
              </h1>
              <p className="mt-1 text-sm leading-relaxed text-[var(--ink-secondary)]">
                Enter the shared demo access code to continue. No account or personal details needed.
              </p>
            </div>
          </div>

          <div className="space-y-2">
            <label
              htmlFor={inputId}
              className="block text-xs font-semibold uppercase tracking-[0.12em] text-[var(--ink-secondary)]"
            >
              Access Code
            </label>
            <div className="relative flex items-center">
              <input
                id={inputId}
                name="demo_access_code"
                type={showCode ? 'text' : 'password'}
                value={code}
                onChange={(e) => {
                  setCode(e.target.value);
                  if (error) setError(null);
                }}
                placeholder="Enter access code"
                autoComplete="off"
                autoCorrect="off"
                autoCapitalize="none"
                spellCheck={false}
                enterKeyHint="go"
                aria-invalid={error ? 'true' : undefined}
                aria-describedby={error ? errorId : undefined}
                required
                className="w-full rounded-md border border-[var(--border-subtle)] bg-[var(--surface-elevated)] py-3 pl-3.5 pr-12 text-[var(--ink-primary)] placeholder:text-[var(--ink-secondary)]"
              />
              <button
                type="button"
                aria-pressed={showCode}
                aria-label={showCode ? 'Hide access code' : 'Show access code'}
                onClick={() => setShowCode((v) => !v)}
                className="absolute right-1.5 inline-flex items-center justify-center rounded-md p-2 text-[var(--ink-secondary)] transition hover:text-[var(--ink-primary)]"
              >
                {showCode ? (
                  <EyeOff className="h-4 w-4" aria-hidden="true" />
                ) : (
                  <Eye className="h-4 w-4" aria-hidden="true" />
                )}
              </button>
            </div>
          </div>

          {error && (
            <div
              id={errorId}
              role="alert"
              className="dc-alert-danger rounded-md px-3.5 py-2.5 text-sm font-medium"
            >
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={submitting}
            className="dc-btn-primary inline-flex w-full items-center justify-center px-5 py-3 text-sm font-semibold uppercase tracking-[0.08em] disabled:opacity-60"
          >
            {submitting ? 'Verifying…' : 'Unlock Demo'}
          </button>
        </form>
      </main>
    </div>
  );
}
