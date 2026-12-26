import { Moon, Sun } from 'lucide-react';
import { useEffect } from 'react';

type ExplicitScheme = 'light' | 'dark';

const STORAGE_KEY = 'color-scheme';

function getSystemScheme(): ExplicitScheme {
  return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
}

function getMetaTag(): HTMLMetaElement | null {
  return document.querySelector('meta[name="color-scheme"]');
}

function readStoredScheme(): ExplicitScheme | null {
  try {
    const val = localStorage.getItem(STORAGE_KEY);
    return val === 'light' || val === 'dark' ? val : null;
  } catch {
    return null;
  }
}

function applyMetaScheme(stored: ExplicitScheme | null) {
  const meta = getMetaTag();
  if (meta) {
    meta.content = stored ?? 'light dark';
  }
  const effective = stored ?? getSystemScheme();
  const lightThemeMeta = document.querySelector(
    'meta[name="theme-color"][media*="light"]',
  ) as HTMLMetaElement | null;
  const darkThemeMeta = document.querySelector(
    'meta[name="theme-color"][media*="dark"]',
  ) as HTMLMetaElement | null;
  const hex = effective === 'dark' ? '#000000' : '#f6f6f7';
  if (lightThemeMeta) lightThemeMeta.content = hex;
  if (darkThemeMeta) darkThemeMeta.content = hex;
}

export function ThemeToggle() {
  useEffect(() => {
    applyMetaScheme(readStoredScheme());

    const onStorage = (event: StorageEvent) => {
      if (event.key === STORAGE_KEY) {
        const next =
          event.newValue === 'light' || event.newValue === 'dark' ? event.newValue : null;
        applyMetaScheme(next);
      }
    };
    const mql = window.matchMedia('(prefers-color-scheme: dark)');
    const onSystemChange = () => {
      if (readStoredScheme() === null) {
        applyMetaScheme(null);
      }
    };

    window.addEventListener('storage', onStorage);
    mql.addEventListener('change', onSystemChange);
    return () => {
      window.removeEventListener('storage', onStorage);
      mql.removeEventListener('change', onSystemChange);
    };
  }, []);

  const handleToggle = () => {
    const system = getSystemScheme();
    const currentRendered = readStoredScheme() ?? system;
    const target: ExplicitScheme = currentRendered === 'dark' ? 'light' : 'dark';

    // 2-state rule: only persist when diverging from current system preference.
    // Removing when matching lets the page follow future OS theme changes automatically.
    const nextStored: ExplicitScheme | null = target === system ? null : target;
    try {
      if (nextStored === null) {
        localStorage.removeItem(STORAGE_KEY);
      } else {
        localStorage.setItem(STORAGE_KEY, nextStored);
      }
    } catch {
      // Proceed even if storage is blocked in private/restricted browsers.
    }
    applyMetaScheme(nextStored);
  };

  return (
    <button
      type="button"
      onClick={handleToggle}
      className="inline-flex items-center justify-center rounded-md border border-[var(--border-subtle)] bg-[var(--surface-card)] px-2.5 py-1.5 text-[var(--ink-primary)] transition hover:bg-[var(--surface-elevated)]"
      title="Toggle light / dark appearance"
    >
      {/* Shown when currently light -> clicking switches to dark */}
      <span className="theme-icon-light items-center gap-1.5 text-xs font-medium tracking-wide">
        <Moon className="h-4 w-4 shrink-0" aria-hidden="true" />
        <span className="sr-only">Switch to dark mode</span>
        <span aria-hidden="true" className="hidden sm:inline">
          Dark
        </span>
      </span>
      {/* Shown when currently dark -> clicking switches to light */}
      <span className="theme-icon-dark items-center gap-1.5 text-xs font-medium tracking-wide">
        <Sun className="h-4 w-4 shrink-0" aria-hidden="true" />
        <span className="sr-only">Switch to light mode</span>
        <span aria-hidden="true" className="hidden sm:inline">
          Light
        </span>
      </span>
    </button>
  );
}
