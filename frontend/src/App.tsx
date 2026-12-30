import { Lock } from 'lucide-react';
import { useCallback, useEffect, useRef, useState } from 'react';
import { AccessCodeGate } from './components/AccessCodeGate';
import { AnalyzingStep } from './components/AnalyzingStep';
import { BrandMark } from './components/BrandMark';
import {
  ConsentCaptureStep,
  type SelectedPhotoItem,
} from './components/ConsentCaptureStep';
import { ContextChipsStep } from './components/ContextChipsStep';
import { HistoryDrawer } from './components/HistoryDrawer';
import { InstallHint } from './components/InstallHint';
import { PrivacyDialog } from './components/PrivacyDialog';
import { ResultStep } from './components/ResultStep';
import { ScopeDrawer } from './components/ScopeDrawer';
import { StepProgress } from './components/StepProgress';
import { ThemeToggle } from './components/ThemeToggle';
import {
  UnauthorizedError,
  analyzeSkinImage,
  fetchHealthInfo,
  verifyDemoAccessCode,
} from './lib/api';
import { COPY } from './lib/i18n';
import { runImagePrecheck } from './lib/imagePrecheck';
import { resizeImageForUpload } from './lib/imageResize';
import {
  clearAllHistory,
  deleteHistoryEntry,
  listHistoryEntries,
  makeThumbnailDataUrl,
  saveHistoryEntry,
  type LocalHistoryEntry,
} from './lib/localHistory';
import { CONSENT_VERSION, type SkinTriageResult, type UserContext } from './types';

type FlowStep = 1 | 2 | 3 | 4;
type AuthState = 'checking' | 'open' | 'locked' | 'unlocked';

const DEMO_CODE_STORAGE_KEY = 'dc-demo-code';

function readStoredDemoCode(): string {
  try {
    return localStorage.getItem(DEMO_CODE_STORAGE_KEY) ?? '';
  } catch {
    return '';
  }
}

function writeStoredDemoCode(code: string | null): void {
  try {
    if (code) localStorage.setItem(DEMO_CODE_STORAGE_KEY, code);
    else localStorage.removeItem(DEMO_CODE_STORAGE_KEY);
  } catch {
    // Ignore blocked storage in private browsing
  }
}

const INITIAL_CONTEXT: UserContext = {
  duration: '2_to_7_days',
  body_location: 'arms_or_hands',
  symptoms: [],
  spreading: false,
  is_new_or_changing_spot: false,
  high_risk_zone: false,
  age_band: 'unspecified',
  prior_treatments: [],
  exposures: [],
  other_affected_sites: [],
  personal_or_family_history: [],
  bumps_fade_within_24h: false,
  itch_worse_at_night: false,
  laterality: 'unsure',
  abcde_flags: [],
  free_text_note: '',
  consent_accepted: false,
  consent_version: CONSENT_VERSION,
  consent_timestamp_utc: null,
};

export function App() {
  const [step, setStep] = useState<FlowStep>(1);
  const [authState, setAuthState] = useState<AuthState>('checking');
  const [accessCodeRequired, setAccessCodeRequired] = useState(false);
  const [demoCode, setDemoCode] = useState('');
  const [authError, setAuthError] = useState<string | null>(null);
  const [photos, setPhotos] = useState<SelectedPhotoItem[]>([]);
  const [context, setContext] = useState<UserContext>(INITIAL_CONTEXT);
  const [stageLabel, setStageLabel] = useState('Preparing photos...');
  const [result, setResult] = useState<SkinTriageResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [resetCount, setResetCount] = useState(0);
  const [privacyOpen, setPrivacyOpen] = useState(false);
  const [historyEntries, setHistoryEntries] = useState<LocalHistoryEntry[]>([]);
  const [savedLocal, setSavedLocal] = useState(false);
  const abortRef = useRef<AbortController | null>(null);
  const mainRef = useRef<HTMLElement | null>(null);
  const photosRef = useRef<SelectedPhotoItem[]>([]);

  const copy = COPY;

  useEffect(() => {
    photosRef.current = photos;
  }, [photos]);

  useEffect(() => {
    void listHistoryEntries().then(setHistoryEntries);
    const controller = new AbortController();
    void (async () => {
      try {
        const health = await fetchHealthInfo(controller.signal);
        if (!health.access_code_required) {
          setAccessCodeRequired(false);
          setAuthState('open');
          return;
        }
        setAccessCodeRequired(true);
        const saved = readStoredDemoCode();
        if (!saved) {
          setAuthState('locked');
          return;
        }
        try {
          await verifyDemoAccessCode(saved);
          setDemoCode(saved);
          setAuthState('unlocked');
        } catch (err) {
          if (err instanceof UnauthorizedError) {
            writeStoredDemoCode(null);
          } else {
            setAuthError(err instanceof Error ? err.message : null);
          }
          setAuthState('locked');
        }
      } catch (err) {
        if (err instanceof DOMException && err.name === 'AbortError') return;
        setAuthState('open');
      }
    })();
    return () => {
      controller.abort();
      for (const p of photosRef.current) URL.revokeObjectURL(p.previewUrl);
      abortRef.current?.abort();
    };
  }, []);

  useEffect(() => {
    const heading = mainRef.current?.querySelector('h2');
    if (heading instanceof HTMLElement) {
      heading.focus({ preventScroll: false });
    }
  }, [step, resetCount]);

  const handleAddPhotos = useCallback((files: File[]) => {
    const first = files[0];
    if (!first) return;
    const item: SelectedPhotoItem = {
      id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
      file: first,
      previewUrl: URL.createObjectURL(first),
      precheck: null,
    };
    setPhotos((prev) => {
      for (const old of prev) URL.revokeObjectURL(old.previewUrl);
      return [item];
    });
    setError(null);
    setSavedLocal(false);

    // Run lightweight offline blur/glare/lighting pre-flight check asynchronously
    void runImagePrecheck(item.file).then((precheck) => {
      setPhotos((curr) =>
        curr.map((p) => (p.id === item.id ? { ...p, precheck } : p)),
      );
    });
  }, []);

  const handleRemovePhoto = useCallback((id: string) => {
    setPhotos((prev) => {
      const target = prev.find((p) => p.id === id);
      if (target) URL.revokeObjectURL(target.previewUrl);
      return prev.filter((p) => p.id !== id);
    });
    setError(null);
    setSavedLocal(false);
  }, []);

  const handleClearPhotos = useCallback(() => {
    setPhotos((prev) => {
      for (const p of prev) URL.revokeObjectURL(p.previewUrl);
      return [];
    });
    setError(null);
    setSavedLocal(false);
  }, []);

  const handleConsentChange = (checked: boolean) => {
    setContext((prev) => ({
      ...prev,
      consent_accepted: checked,
      consent_version: CONSENT_VERSION,
      consent_timestamp_utc: checked ? new Date().toISOString() : null,
    }));
  };

  const handleAnalyze = async () => {
    if (photos.length === 0) {
      setError('Please select at least one photo before running observations.');
      setStep(1);
      return;
    }

    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setError(null);
    setSavedLocal(false);
    setStep(3);
    setStageLabel('Preparing photo and stripping EXIF metadata...');

    try {
      const resizedAll = await Promise.all(
        photos.map((item) => resizeImageForUpload(item.file)),
      );
      const [primary, ...extras] = resizedAll;
      if (!primary) {
        setError('Could not prepare primary photo for upload.');
        setStep(1);
        return;
      }
      setStageLabel('Reviewing skin photo and context...');
      const triageResult = await analyzeSkinImage(
        primary,
        extras,
        context,
        demoCode,
        controller.signal,
      );
      setResult(triageResult);
      setStep(4);
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') return;
      if (err instanceof UnauthorizedError) {
        writeStoredDemoCode(null);
        setDemoCode('');
        setAuthError('Demo access code expired or changed. Please enter it again.');
        setAuthState('locked');
        setStep(1);
        return;
      }
      const message =
        err instanceof Error
          ? err.message
          : 'Could not complete visual analysis. Please check your connection and retry.';
      setError(message);
      setStep(1);
    }
  };

  const handleSaveLocal = async () => {
    if (!result || savedLocal) return;
    const thumb = await makeThumbnailDataUrl(photos[0]?.file ?? null);
    const entry: LocalHistoryEntry = {
      id: result.meta.request_id,
      createdAtIso: new Date().toISOString(),
      bodyLocation: context.body_location,
      urgencyLevel: result.urgency_level,
      topConsideration:
        result.possible_conditions[0]?.display_label ?? 'Unclear visual pattern',
      thumbnailDataUrl: thumb,
      imageCount: result.meta.image_count ?? photos.length,
      note: context.free_text_note.trim(),
    };
    try {
      await saveHistoryEntry(entry);
      setSavedLocal(true);
      setHistoryEntries(await listHistoryEntries());
    } catch (err) {
      console.warn('Could not save entry to local browser storage:', err);
    }
  };

  const handleDeleteHistory = async (id: string) => {
    await deleteHistoryEntry(id);
    setHistoryEntries(await listHistoryEntries());
  };

  const handleClearHistory = async () => {
    await clearAllHistory();
    setHistoryEntries([]);
  };

  const handleResetHome = () => {
    abortRef.current?.abort();
    handleClearPhotos();
    setContext(INITIAL_CONTEXT);
    setResult(null);
    setStageLabel('Preparing photos...');
    setStep(1);
    setResetCount((n) => n + 1);
    window.scrollTo({ top: 0, behavior: 'auto' });
  };

  const handleRetakePhoto = () => {
    abortRef.current?.abort();
    handleClearPhotos();
    setResult(null);
    setStep(1);
  };

  const handleUnlock = async (entered: string) => {
    await verifyDemoAccessCode(entered);
    writeStoredDemoCode(entered);
    setDemoCode(entered);
    setAuthError(null);
    setAuthState('unlocked');
  };

  const handleLock = () => {
    abortRef.current?.abort();
    writeStoredDemoCode(null);
    setDemoCode('');
    handleClearPhotos();
    setContext(INITIAL_CONTEXT);
    setResult(null);
    setStep(1);
    setAuthError(null);
    setAuthState('locked');
  };

  if (authState === 'checking') {
    return (
      <div className="app-shell flex min-h-[100dvh] items-center justify-center text-xs uppercase tracking-[0.14em] text-[var(--ink-secondary)]">
        Loading DermaCortex…
      </div>
    );
  }

  if (authState === 'locked') {
    return <AccessCodeGate initialError={authError} onUnlock={handleUnlock} />;
  }

  return (
    <div className="app-shell">
      <header className="mb-3.5 flex items-center justify-between gap-2 border-b border-[var(--border-soft)] pb-3">
        <button
          type="button"
          onClick={handleResetHome}
          aria-label="DermaCortex home — reset and refresh interface"
          title="Reset to start"
          className="group inline-flex cursor-pointer items-center gap-2.5 rounded-md px-1 py-1 text-left text-[var(--ink-primary)] transition hover:opacity-75"
        >
          <BrandMark className="h-8 w-8 shrink-0" />
          <span className="leading-none">
            <span className="block text-sm font-semibold uppercase tracking-[0.16em]">
              DermaCortex
            </span>
            <span className="mt-0.5 block text-xs font-normal tracking-wide text-[var(--ink-secondary)]">
              {copy.tagline}
            </span>
          </span>
        </button>

        <div className="flex items-center gap-2">
          {accessCodeRequired && (
            <button
              type="button"
              onClick={handleLock}
              aria-label="Lock demo session"
              title="Lock demo"
              className="inline-flex items-center justify-center rounded-md border border-[var(--border-subtle)] bg-[var(--surface-card)] px-2.5 py-1.5 text-[var(--ink-primary)] transition hover:bg-[var(--surface-elevated)]"
            >
              <Lock className="h-4 w-4 shrink-0" aria-hidden="true" />
            </button>
          )}
          <ThemeToggle />
        </div>
      </header>

      <InstallHint />
      <ScopeDrawer key={`scope-${resetCount}`} summaryLabel={copy.scopeSummary} />
      {step === 1 && (
        <HistoryDrawer
          entries={historyEntries}
          onDelete={(id) => {
            void handleDeleteHistory(id);
          }}
          onClearAll={() => {
            void handleClearHistory();
          }}
        />
      )}
      <StepProgress currentStep={step} labels={copy.stepLabels} />

      <main ref={mainRef}>
        {step === 1 && (
          <ConsentCaptureStep
            key={`capture-${resetCount}`}
            copy={copy}
            consentAccepted={context.consent_accepted}
            onConsentChange={handleConsentChange}
            onOpenPrivacy={() => setPrivacyOpen(true)}
            photos={photos}
            onAddPhotos={handleAddPhotos}
            onRemovePhoto={handleRemovePhoto}
            onContinue={() => {
              setError(null);
              setStep(2);
            }}
            error={error}
          />
        )}

        {step === 2 && (
          <ContextChipsStep
            copy={copy}
            context={context}
            photos={photos}
            onChange={setContext}
            onBack={() => setStep(1)}
            onAnalyze={() => {
              void handleAnalyze();
            }}
          />
        )}

        {step === 3 && (
          <AnalyzingStep
            copy={copy}
            stageLabel={stageLabel}
          />
        )}

        {step === 4 && result && (
          <ResultStep
            copy={copy}
            result={result}
            context={context}
            photos={photos}
            onEditContext={() => setStep(2)}
            onStartOver={handleResetHome}
            onRetakePhoto={handleRetakePhoto}
            onSaveLocal={handleSaveLocal}
            savedLocal={savedLocal}
          />
        )}
      </main>

      <footer className="mt-8 border-t border-[var(--border-soft)] pt-4 text-center text-xs leading-relaxed text-[var(--ink-secondary)]">
        <p>{copy.footerNote}</p>
        <button
          type="button"
          onClick={() => setPrivacyOpen(true)}
          className="mt-1.5 inline-block font-semibold text-[var(--ink-primary)] underline underline-offset-4 hover:opacity-75"
        >
          {copy.viewPrivacy}
        </button>
      </footer>

      <PrivacyDialog
        open={privacyOpen}
        onClose={() => setPrivacyOpen(false)}
        title={copy.privacyTitle}
      />
    </div>
  );
}

export default App;
