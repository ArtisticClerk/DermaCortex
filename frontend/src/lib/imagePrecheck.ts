export interface PrecheckResult {
  ok: boolean;
  warnings: string[];
  brightnessMean: number;
  glareRatio: number;
  sharpnessScore: number;
}

/**
 * Lightweight offline pre-flight check run in-browser before uploading / spending VLM credits.
 * Advises users without blocking valid photos (since real smartphone skin photos vary widely).
 */
export async function runImagePrecheck(file: File): Promise<PrecheckResult> {
  const url = URL.createObjectURL(file);
  try {
    const img = await new Promise<HTMLImageElement>((resolve, reject) => {
      const el = new Image();
      el.onload = () => resolve(el);
      el.onerror = () => reject(new Error('Could not decode image for preview check.'));
      el.src = url;
    });

    const maxSide = 256;
    const scale = Math.min(1, maxSide / Math.max(img.width, img.height));
    const w = Math.max(16, Math.round(img.width * scale));
    const h = Math.max(16, Math.round(img.height * scale));
    const canvas = document.createElement('canvas');
    canvas.width = w;
    canvas.height = h;
    const ctx = canvas.getContext('2d', { willReadFrequently: true });
    if (!ctx) {
      return { ok: true, warnings: [], brightnessMean: 128, glareRatio: 0, sharpnessScore: 10 };
    }
    ctx.drawImage(img, 0, 0, w, h);
    const { data } = ctx.getImageData(0, 0, w, h);
    const count = w * h;
    const lum = new Float32Array(count);

    let sum = 0;
    let clipped = 0;
    for (let i = 0; i < count; i++) {
      const r = data[i * 4] ?? 0;
      const g = data[i * 4 + 1] ?? 0;
      const b = data[i * 4 + 2] ?? 0;
      const y = 0.299 * r + 0.587 * g + 0.114 * b;
      lum[i] = y;
      sum += y;
      if (y >= 248) clipped++;
    }
    const mean = sum / count;
    const glareRatio = clipped / count;

    // Discrete Laplacian energy (stddev proxy)
    let lapSum = 0;
    let lapSq = 0;
    let lapN = 0;
    for (let y = 1; y < h - 1; y++) {
      for (let x = 1; x < w - 1; x++) {
        const idx = y * w + x;
        const c = lum[idx] ?? 0;
        const val =
          4 * c -
          (lum[idx - 1] ?? c) -
          (lum[idx + 1] ?? c) -
          (lum[idx - w] ?? c) -
          (lum[idx + w] ?? c);
        lapSum += val;
        lapSq += val * val;
        lapN++;
      }
    }
    const lapMean = lapN ? lapSum / lapN : 0;
    const sharpnessScore = lapN ? Math.sqrt(Math.max(0, lapSq / lapN - lapMean * lapMean)) : 0;

    const warnings: string[] = [];
    if (mean < 52) {
      warnings.push('Looks dim — try brighter natural daylight before analyzing.');
    } else if (mean > 225) {
      warnings.push('Looks overexposed — turn off flash or step back from direct glare.');
    } else if (glareRatio > 0.12) {
      warnings.push('Noticeable flash glare detected — angle camera slightly to reduce shine.');
    }
    if (sharpnessScore < 7.0) {
      warnings.push('May be slightly blurry — tap to focus and hold steady at 15–20 cm.');
    }

    return {
      ok: warnings.length === 0,
      warnings,
      brightnessMean: mean,
      glareRatio,
      sharpnessScore,
    };
  } catch {
    return { ok: true, warnings: [], brightnessMean: 128, glareRatio: 0, sharpnessScore: 10 };
  } finally {
    URL.revokeObjectURL(url);
  }
}
