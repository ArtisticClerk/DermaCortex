import {
  AlertTriangle,
  Camera,
  ChevronRight,
  FolderOpen,
  ImagePlus,
  ShieldCheck,
  Sun,
  Trash2,
  UploadCloud,
} from 'lucide-react';
import { useEffect, useId, useState } from 'react';
import type { CopyBundle } from '../lib/i18n';
import type { PrecheckResult } from '../lib/imagePrecheck';
import { isSupportedImageFile } from '../lib/imageResize';

export interface SelectedPhotoItem {
  id: string;
  file: File;
  previewUrl: string;
  precheck: PrecheckResult | null;
}

interface ConsentCaptureStepProps {
  copy: CopyBundle;
  consentAccepted: boolean;
  onConsentChange: (checked: boolean) => void;
  onOpenPrivacy: () => void;
  photos: SelectedPhotoItem[];
  onAddPhotos: (files: File[]) => void;
  onRemovePhoto: (id: string) => void;
  onContinue: () => void;
  error: string | null;
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function ConsentCaptureStep({
  copy,
  consentAccepted,
  onConsentChange,
  onOpenPrivacy,
  photos,
  onAddPhotos,
  onRemovePhoto,
  onContinue,
  error,
}: ConsentCaptureStepProps) {
  const headingId = useId();
  const consentId = useId();
  const consentHelpId = useId();
  const cameraId = useId();
  const libraryId = useId();
  const filesId = useId();
  const [localError, setLocalError] = useState<string | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [previewFailed, setPreviewFailed] = useState(false);

  const isInsecureHttp =
    typeof window !== 'undefined' && !window.isSecureContext;

  const primaryPhoto = photos[0] ?? null;

  useEffect(() => {
    setPreviewFailed(false);
  }, [primaryPhoto?.id]);

  const acceptFiles = (fileList: FileList | File[] | null | undefined) => {
    if (!fileList || fileList.length === 0) return;
    const firstImage = Array.from(fileList).find((f) => isSupportedImageFile(f));
    if (!firstImage) {
      setLocalError('Please choose an image file (JPEG, PNG, WebP, or HEIC).');
      return;
    }
    setLocalError(null);
    onAddPhotos([firstImage]);
  };

  const handleInputChange = (event: React.ChangeEvent<HTMLInputElement>) => {
    acceptFiles(event.target.files);
    event.target.value = '';
  };

  const handleDrop = (event: React.DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setIsDragging(false);
    acceptFiles(event.dataTransfer.files);
  };

  const handleSubmit = (event: React.FormEvent) => {
    event.preventDefault();
    if (!consentAccepted) {
      setLocalError('Please enable the privacy consent switch before continuing.');
      document.getElementById(consentId)?.focus();
      return;
    }
    if (!primaryPhoto) {
      setLocalError('Please take or select a skin photo first.');
      document.getElementById(cameraId)?.focus();
      return;
    }
    setLocalError(null);
    onContinue();
  };

  const displayedError = localError ?? error;
  const warnings = primaryPhoto?.precheck?.warnings ?? [];

  return (
    <form
      onSubmit={handleSubmit}
      aria-labelledby={headingId}
      className="space-y-4"
      noValidate
    >
      {isInsecureHttp && (
        <div role="note" className="dc-alert-warn flex items-start gap-2.5 rounded-md px-4 py-3 text-sm">
          <AlertTriangle
            className="mt-0.5 h-5 w-5 shrink-0"
            style={{ color: 'var(--warn-icon)' }}
            aria-hidden="true"
          />
          <span>{copy.httpWarning}</span>
        </div>
      )}

      <div className="space-y-1">
        <h2
          id={headingId}
          tabIndex={-1}
          className="step-heading font-semibold text-[var(--ink-primary)] focus:outline-none"
        >
          {copy.captureTitle}
        </h2>
        <p className="text-sm leading-relaxed text-[var(--ink-secondary)]">
          {copy.captureLead}
        </p>
      </div>

      <div className="space-y-4 lg:grid lg:grid-cols-12 lg:items-start lg:gap-4 lg:space-y-0">
        {/* 3-Way Source Picker — first in DOM & Tab order so mobile users see Take Photo above the fold */}
        <section className="dc-card p-4 lg:col-span-5 lg:col-start-8 lg:row-start-1">
          <p className="text-xs font-semibold uppercase tracking-[0.12em] text-[var(--ink-secondary)]">
            {copy.inputSource}
          </p>
          <p className="mt-1 text-xs text-[var(--ink-secondary)]">{copy.addAngleHint}</p>

          <div className="mt-3.5 space-y-2.5">
            <div>
              <input
                id={cameraId}
                name="camera_photo"
                type="file"
                accept="image/*"
                capture="environment"
                onChange={handleInputChange}
                className="visually-hidden"
              />
              <label
                htmlFor={cameraId}
                className="dc-btn-primary flex w-full cursor-pointer items-center justify-between gap-3 px-4 py-3.5"
              >
                <span className="flex items-center gap-3">
                  <Camera className="h-5 w-5 shrink-0" aria-hidden="true" />
                  <span className="text-left">
                    <span className="block text-base font-semibold">{copy.takePhoto}</span>
                    <span className="block text-xs opacity-85">{copy.takePhotoSub}</span>
                  </span>
                </span>
                <ChevronRight className="h-5 w-5 shrink-0 opacity-85" aria-hidden="true" />
              </label>
            </div>

            <div className="grid grid-cols-2 gap-2.5">
              <div>
                <input
                  id={libraryId}
                  name="photo_library"
                  type="file"
                  accept="image/jpeg,image/png,image/webp,image/heic,image/heif"
                  onChange={handleInputChange}
                  className="visually-hidden"
                />
                <label
                  htmlFor={libraryId}
                  className="dc-btn-secondary flex w-full cursor-pointer items-center justify-center gap-1.5 px-2.5 py-3 text-xs font-medium sm:gap-2 sm:px-3.5 sm:text-sm"
                >
                  <ImagePlus className="h-4 w-4 shrink-0" aria-hidden="true" />
                  <span>{copy.photoLibrary}</span>
                </label>
              </div>

              <div>
                <input
                  id={filesId}
                  name="file_system_photo"
                  type="file"
                  onChange={handleInputChange}
                  className="visually-hidden"
                />
                <label
                  htmlFor={filesId}
                  className="dc-btn-secondary flex w-full cursor-pointer items-center justify-center gap-1.5 px-2.5 py-3 text-xs font-medium sm:gap-2 sm:px-3.5 sm:text-sm"
                >
                  <FolderOpen className="h-4 w-4 shrink-0" aria-hidden="true" />
                  <span>{copy.browseFiles}</span>
                </label>
              </div>
            </div>
          </div>
        </section>

        {/* Preview Studio & Capture Guidelines — spans left column on desktop */}
        <section className="dc-card flex flex-col justify-between p-4 sm:p-5 lg:col-span-7 lg:col-start-1 lg:row-span-2 lg:row-start-1">
          <div>
            {primaryPhoto && (
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <p className="truncate text-xs font-medium text-[var(--ink-primary)] tabular-nums">
                  {primaryPhoto.file.name}
                </p>
                <button
                  type="button"
                  onClick={() => onRemovePhoto(primaryPhoto.id)}
                  className="dc-btn-secondary inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium"
                >
                  <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Remove</span>
                </button>
              </div>
            )}

            {/* Primary Dropzone / Preview Frame */}
            <div
              onDragOver={(e) => {
                e.preventDefault();
                setIsDragging(true);
              }}
              onDragLeave={() => setIsDragging(false)}
              onDrop={handleDrop}
              data-dragging={isDragging ? 'true' : 'false'}
              className={`capture-dropzone relative flex w-full items-center justify-center overflow-hidden ${
                primaryPhoto && !previewFailed ? 'preview-frame' : 'preview-frame-empty'
              }`}
            >
              {primaryPhoto ? (
                previewFailed ? (
                  <div className="px-6 py-5 text-center">
                    <p className="text-sm font-medium text-[var(--ink-primary)]">
                      Preview unavailable in this browser
                    </p>
                    <p className="mt-1 text-xs text-[var(--ink-secondary)]">
                      HEIC photos are converted to EXIF-stripped JPEG on the server.
                    </p>
                  </div>
                ) : (
                  <img
                    src={primaryPhoto.previewUrl}
                    alt="Selected skin photo preview"
                    onError={() => setPreviewFailed(true)}
                    className="h-full w-full object-contain"
                  />
                )
              ) : (
                <div className="px-5 py-5 text-center">
                  <div className="mx-auto flex h-11 w-11 items-center justify-center rounded-md border border-[var(--border-soft)] bg-[var(--surface-card)] text-[var(--ink-primary)]">
                    <UploadCloud className="h-5 w-5" aria-hidden="true" />
                  </div>
                  <p className="mt-2.5 text-sm font-medium text-[var(--ink-primary)]">
                    {isDragging ? 'Release to load image' : copy.noImage}
                  </p>
                  <p className="mt-1 text-xs text-[var(--ink-secondary)]">{copy.dropHint}</p>
                </div>
              )}
            </div>

            {primaryPhoto && (
              <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-md border border-[var(--border-soft)] bg-[var(--surface-elevated)] px-3 py-2 text-xs text-[var(--ink-secondary)] tabular-nums">
                <span>
                  {formatBytes(primaryPhoto.file.size)} · max 1024 px JPEG · EXIF stripped
                </span>
              </div>
            )}

            {/* Offline Pre-flight Image Quality Warnings */}
            {warnings.length > 0 && (
              <div
                role="status"
                className="dc-alert-warn mt-3 rounded-md px-3.5 py-2.5 text-xs leading-relaxed"
              >
                <p className="font-semibold">Quick photo quality check (before uploading):</p>
                <ul className="mt-1 list-disc space-y-0.5 pl-4">
                  {warnings.map((w) => (
                    <li key={w}>{w}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>

          {/* Lighting Spec Strip */}
          <div className="mt-4 border-t border-[var(--border-soft)] pt-3.5 text-xs text-[var(--ink-secondary)]">
            <div className="flex items-start gap-2.5">
              <Sun className="mt-0.5 h-4 w-4 shrink-0 text-[var(--ink-primary)]" aria-hidden="true" />
              <div className="w-full">
                <p className="font-semibold uppercase tracking-[0.1em] text-[var(--ink-primary)]">
                  {copy.captureGuidelines}
                </p>
                <ul className="mt-1.5 grid grid-cols-1 gap-x-6 gap-y-1 sm:grid-cols-2">
                  {copy.tips.map((tip) => (
                    <li key={tip}>• {tip}</li>
                  ))}
                </ul>
              </div>
            </div>
          </div>
        </section>

        {/* Consent Switch Card + Continue */}
        <section className="space-y-3 lg:col-span-5 lg:col-start-8 lg:row-start-2">
          <div className="dc-card p-4">
            <div className="flex items-start justify-between gap-4">
              <div className="flex items-start gap-3">
                <ShieldCheck
                  className="mt-0.5 h-5 w-5 shrink-0 text-[var(--ink-primary)]"
                  aria-hidden="true"
                />
                <div>
                  <label
                    htmlFor={consentId}
                    className="block cursor-pointer text-sm font-semibold text-[var(--ink-primary)]"
                  >
                    {copy.consentTitle}
                  </label>
                  <p
                    id={consentHelpId}
                    className="mt-1.5 text-xs leading-relaxed text-[var(--ink-secondary)]"
                  >
                    {copy.consentBody}
                  </p>
                  <button
                    type="button"
                    onClick={onOpenPrivacy}
                    className="mt-2 text-xs font-semibold text-[var(--ink-primary)] underline underline-offset-4 transition hover:opacity-75"
                  >
                    {copy.viewPrivacy}
                  </button>
                </div>
              </div>
              <input
                id={consentId}
                name="consent_accepted"
                type="checkbox"
                checked={consentAccepted}
                onChange={(e) => {
                  onConsentChange(e.target.checked);
                  if (e.target.checked) setLocalError(null);
                }}
                aria-describedby={consentHelpId}
                required
                {...({ switch: '' } as Record<string, string>)}
              />
            </div>
          </div>

          {displayedError && (
            <div role="alert" className="dc-alert-danger rounded-md px-4 py-3 text-sm font-medium">
              {displayedError}
            </div>
          )}

          <button
            type="submit"
            enterKeyHint="next"
            className="dc-btn-primary inline-flex w-full items-center justify-center gap-2 px-5 py-3.5 text-base font-semibold uppercase tracking-[0.06em]"
          >
            <span>{copy.continueBtn}</span>
            <ChevronRight className="h-5 w-5 shrink-0" aria-hidden="true" />
          </button>
        </section>
      </div>
    </form>
  );
}
