import { Download, Share, X } from 'lucide-react';
import { useEffect, useState } from 'react';

interface BeforeInstallPromptEvent extends Event {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: 'accepted' | 'dismissed' }>;
}

export function InstallHint() {
  const [deferredPrompt, setDeferredPrompt] = useState<BeforeInstallPromptEvent | null>(null);
  const [showIosTip, setShowIosTip] = useState(false);
  const [dismissed, setDismissed] = useState(false);

  useEffect(() => {
    const isStandalone =
      window.matchMedia('(display-mode: standalone)').matches ||
      (navigator as Navigator & { standalone?: boolean }).standalone === true;
    if (isStandalone) return;

    const ua = navigator.userAgent;
    const isIos =
      /iPad|iPhone|iPod/.test(ua) ||
      (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
    const isSafari = /Safari/.test(ua) && !/CriOS|FxiOS|EdgiOS/.test(ua);
    if (isIos && isSafari) {
      setShowIosTip(true);
    }

    const onBeforeInstall = (event: Event) => {
      event.preventDefault();
      setDeferredPrompt(event as BeforeInstallPromptEvent);
    };
    window.addEventListener('beforeinstallprompt', onBeforeInstall);
    return () => window.removeEventListener('beforeinstallprompt', onBeforeInstall);
  }, []);

  if (dismissed || (!deferredPrompt && !showIosTip)) {
    return null;
  }

  const handleInstall = async () => {
    if (!deferredPrompt) return;
    await deferredPrompt.prompt();
    await deferredPrompt.userChoice;
    setDeferredPrompt(null);
  };

  return (
    <div className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-md border border-[var(--border-soft)] bg-[var(--surface-card)] px-4 py-2.5 text-xs text-[var(--ink-primary)]">
      {deferredPrompt ? (
        <>
          <span className="inline-flex items-center gap-2 font-medium">
            <Download className="h-4 w-4 shrink-0 text-[var(--ink-secondary)]" aria-hidden="true" />
            Install DermaCortex on your home screen for quick mobile access.
          </span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => {
                void handleInstall();
              }}
              className="dc-btn-primary px-3 py-1.5 text-xs font-semibold"
            >
              Install
            </button>
            <button
              type="button"
              onClick={() => setDismissed(true)}
              aria-label="Dismiss install banner"
              className="rounded-md p-1 text-[var(--ink-secondary)] transition hover:bg-[var(--surface-elevated)] hover:text-[var(--ink-primary)]"
            >
              <X className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
        </>
      ) : (
        <>
          <span className="inline-flex items-center gap-2 font-medium">
            <Share className="h-4 w-4 shrink-0 text-[var(--ink-secondary)]" aria-hidden="true" />
            On iPhone / iPad: tap Share, then <strong>Add to Home Screen</strong> to install DermaCortex.
          </span>
          <button
            type="button"
            onClick={() => setDismissed(true)}
            aria-label="Dismiss install hint"
            className="rounded-md p-1 text-[var(--ink-secondary)] transition hover:bg-[var(--surface-elevated)] hover:text-[var(--ink-primary)]"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </>
      )}
    </div>
  );
}
