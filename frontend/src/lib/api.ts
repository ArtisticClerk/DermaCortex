import type { SkinTriageResult, UserContext } from '../types';
import type { ResizedImage } from './imageResize';

const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? '').trim().replace(/\/$/, '') || '/api';

export class UnauthorizedError extends Error {
  constructor(message = 'Valid demo access code required.') {
    super(message);
    this.name = 'UnauthorizedError';
  }
}

export interface HealthInfo {
  access_code_required?: boolean;
  daily_scans_remaining?: number;
  max_daily_scans?: number;
}

export async function fetchHealthInfo(signal?: AbortSignal): Promise<HealthInfo> {
  const response = await fetch(`${API_BASE}/health`, { cache: 'no-store', signal });
  if (!response.ok) {
    throw new Error(`Health check failed (${response.status}).`);
  }
  return (await response.json()) as HealthInfo;
}

export async function verifyDemoAccessCode(code: string): Promise<void> {
  const response = await fetch(`${API_BASE}/auth/verify`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ code: code.trim() }),
    cache: 'no-store',
  });
  if (response.status === 401) {
    throw new UnauthorizedError('Invalid demo access code. Please check and try again.');
  }
  if (!response.ok) {
    let detail = `Verification failed (${response.status}).`;
    try {
      const body = (await response.json()) as { detail?: unknown };
      if (typeof body.detail === 'string' && body.detail.trim()) detail = body.detail;
    } catch {
      // Keep default HTTP message
    }
    throw new Error(detail);
  }
}

export async function analyzeSkinImage(
  primary: ResizedImage,
  extras: ResizedImage[],
  context: UserContext,
  demoCode: string,
  signal?: AbortSignal,
): Promise<SkinTriageResult> {
  const formData = new FormData();
  formData.append('image', primary.blob, primary.filename);
  for (const extra of extras.slice(0, 2)) {
    formData.append('extra_images', extra.blob, extra.filename);
  }
  formData.append('context_json', JSON.stringify(context));

  const headers: Record<string, string> = {};
  if (demoCode.trim()) {
    headers['X-Demo-Code'] = demoCode.trim();
  }

  const response = await fetch(`${API_BASE}/analyze`, {
    method: 'POST',
    headers,
    body: formData,
    signal,
  });

  if (!response.ok) {
    let detail = `Request failed (${response.status}).`;
    try {
      const errorBody = (await response.json()) as { detail?: unknown };
      if (typeof errorBody.detail === 'string' && errorBody.detail.trim()) {
        detail = errorBody.detail;
      }
    } catch {
      // Keep generic HTTP error message when response is not JSON
    }
    if (response.status === 401) {
      throw new UnauthorizedError(detail);
    }
    throw new Error(detail);
  }

  return (await response.json()) as SkinTriageResult;
}
