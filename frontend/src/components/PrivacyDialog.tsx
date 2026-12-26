import { X } from 'lucide-react';
import { useEffect, useRef } from 'react';
import { CONSENT_VERSION } from '../types';

interface PrivacyDialogProps {
  open: boolean;
  onClose: () => void;
  title: string;
}

export function PrivacyDialog({ open, onClose, title }: PrivacyDialogProps) {
  const dialogRef = useRef<HTMLDialogElement | null>(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (open && !dialog.open) {
      dialog.showModal();
    } else if (!open && dialog.open) {
      dialog.close();
    }
  }, [open]);

  return (
    <dialog
      ref={dialogRef}
      className="dc-dialog"
      aria-labelledby="dc-privacy-title"
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      onClick={(e) => {
        if (e.target === dialogRef.current) onClose();
      }}
    >
      <div className="p-6">
        <div className="flex items-start justify-between gap-4 border-b border-[var(--border-soft)] pb-3">
          <div>
            <h2
              id="dc-privacy-title"
              className="text-lg font-semibold text-[var(--ink-primary)]"
            >
              {title}
            </h2>
            <p className="mt-0.5 text-xs uppercase tracking-wider text-[var(--ink-secondary)]">
              Consent Version · {CONSENT_VERSION}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close privacy policy"
            className="rounded-md p-1.5 text-[var(--ink-secondary)] transition hover:bg-[var(--surface-elevated)] hover:text-[var(--ink-primary)]"
          >
            <X className="h-5 w-5" aria-hidden="true" />
          </button>
        </div>

        <div className="mt-4 space-y-3 text-sm leading-relaxed text-[var(--ink-secondary)]">
          <p>
            <strong className="text-[var(--ink-primary)]">POC demo positioning:</strong>{' '}
            DermaCortex is an experimental proof-of-concept demo showcasing AI-assisted visual
            skin screening. Outputs are informational pattern matches only — not a medical
            diagnosis, prescription, or substitute for an in-person dermatologist exam.
          </p>
          <p>
            <strong className="text-[var(--ink-primary)]">Zero server retention (DPDP-aligned):</strong>{' '}
            Photos are resized to max 1024 px JPEG on your device, EXIF/GPS metadata is stripped
            server-side strictly in memory, and image bytes are discarded immediately after the
            response returns. No account or server database stores your images.
          </p>
          <p>
            <strong className="text-[var(--ink-primary)]">AI processing &amp; commercial APIs:</strong>{' '}
            When live AI mode is active, images are analyzed via Google Gemini Paid Tier and, for
            flagged or persistent checks through 31 December 2026, a parallel Anthropic API second
            opinion (automatically reverting to Google Gemini on 1 January 2027). Paid API payloads
            are not used to train provider models under standard commercial API terms. Do not include
            faces or identifying documents unless clinically needed.
          </p>
          <p>
            <strong className="text-[var(--ink-primary)]">Optional device-only history:</strong>{' '}
            If you tap <em>Save to Device History</em> on the summary screen, a compact thumbnail
            and text summary are stored solely inside your own browser&apos;s IndexedDB and can be
            deleted individually or cleared anytime. Nothing is uploaded back to the server.
          </p>
          <p>
            <strong className="text-[var(--ink-primary)]">Emergency note:</strong> In India, call{' '}
            <strong className="text-[var(--ink-primary)]">112 / 108</strong> immediately for lip or
            throat swelling, breathing difficulty, high fever with rash, or rapidly worsening pain.
          </p>
        </div>

        <div className="mt-6 flex justify-end">
          <button
            type="button"
            onClick={onClose}
            className="dc-btn-primary px-5 py-2.5 text-sm font-semibold"
          >
            Done
          </button>
        </div>
      </div>
    </dialog>
  );
}
