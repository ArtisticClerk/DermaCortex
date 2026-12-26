import { ChevronDown, History, Trash2 } from 'lucide-react';
import type { LocalHistoryEntry } from '../lib/localHistory';
import type { UrgencyLevel } from '../types';

const URGENCY_SHORT_LABEL: Record<UrgencyLevel, string> = {
  self_care_observation: 'Monitor',
  routine_dermatologist: 'Routine check',
  prompt_dermatologist: 'Prompt review',
  urgent_medical_care: 'Urgent care',
};

interface HistoryDrawerProps {
  entries: LocalHistoryEntry[];
  onDelete: (id: string) => void;
  onClearAll: () => void;
}

export function HistoryDrawer({ entries, onDelete, onClearAll }: HistoryDrawerProps) {
  if (entries.length === 0) return null;

  return (
    <details className="dc-card group mb-3 overflow-hidden">
      <summary className="flex cursor-pointer list-none items-center justify-between gap-3 px-4 py-3 text-xs font-semibold uppercase tracking-wider text-[var(--ink-secondary)] transition hover:bg-[var(--surface-elevated)] hover:text-[var(--ink-primary)]">
        <span className="inline-flex items-center gap-2">
          <History className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>Device-Only History ({entries.length})</span>
        </span>
        <ChevronDown
          className="h-4 w-4 shrink-0 transition-transform group-open:rotate-180"
          aria-hidden="true"
        />
      </summary>
      <div className="border-t border-[var(--border-soft)] bg-[var(--surface-elevated)] p-4">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2 text-xs text-[var(--ink-secondary)]">
          <span>Stored privately in this browser&apos;s IndexedDB (never uploaded).</span>
          <button
            type="button"
            onClick={onClearAll}
            className="dc-btn-secondary inline-flex items-center gap-1.5 px-2.5 py-1 text-xs font-medium"
          >
            <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Clear All</span>
          </button>
        </div>

        <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          {entries.map((entry) => (
            <li
              key={entry.id}
              className="flex items-start gap-3 rounded-md border border-[var(--border-soft)] bg-[var(--surface-card)] p-3"
            >
              {entry.thumbnailDataUrl && (
                <img
                  src={entry.thumbnailDataUrl}
                  alt="Saved check thumbnail"
                  className="h-16 w-16 shrink-0 rounded-sm border border-[var(--border-soft)] object-cover"
                />
              )}
              <div className="min-w-0 flex-1 text-xs">
                <p className="font-semibold text-[var(--ink-primary)]">
                  {entry.topConsideration}
                </p>
                <p className="mt-0.5 text-[var(--ink-secondary)]">
                  <span className="capitalize">{entry.bodyLocation.replace(/_/g, ' ')}</span> ·{' '}
                  {URGENCY_SHORT_LABEL[entry.urgencyLevel]}
                </p>
                <p className="mt-0.5 text-[var(--ink-secondary)] tabular-nums">
                  {new Date(entry.createdAtIso).toLocaleDateString()} · {entry.imageCount} photo
                  {entry.imageCount > 1 ? 's' : ''}
                </p>
              </div>
              <button
                type="button"
                onClick={() => onDelete(entry.id)}
                aria-label="Delete saved entry"
                className="rounded-md p-1.5 text-[var(--ink-secondary)] transition hover:bg-[var(--surface-elevated)] hover:text-[var(--ink-primary)]"
              >
                <Trash2 className="h-4 w-4" aria-hidden="true" />
              </button>
            </li>
          ))}
        </ul>
      </div>
    </details>
  );
}
