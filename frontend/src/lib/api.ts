import type { SkinTriageResult, UserContext } from '../types';
import type { ResizedImage } from './imageResize';

const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? '').trim().replace(/\/$/, '') || '/api';

export async function analyzeSkinImage(
  primary: ResizedImage,
  extras: ResizedImage[],
  context: UserContext,
  signal?: AbortSignal,
): Promise<SkinTriageResult> {
  const formData = new FormData();
  formData.append('image', primary.blob, primary.filename);
  for (const extra of extras.slice(0, 2)) {
    formData.append('extra_images', extra.blob, extra.filename);
  }
  formData.append('context_json', JSON.stringify(context));

  const response = await fetch(`${API_BASE}/analyze`, {
    method: 'POST',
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
    throw new Error(detail);
  }

  return (await response.json()) as SkinTriageResult;
}
