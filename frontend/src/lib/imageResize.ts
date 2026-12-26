const MAX_EDGE_PX = 1024;
const TARGET_JPEG_QUALITY = 0.86;
const MAX_CLIENT_BYTES = 3 * 1024 * 1024;

export interface ResizedImage {
  blob: Blob;
  filename: string;
  width: number;
  height: number;
  originalBytes: number;
}

function loadFallbackImage(file: File): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => {
      URL.revokeObjectURL(url);
      resolve(img);
    };
    img.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error('Could not decode selected image file.'));
    };
    img.src = url;
  });
}

function canvasToJpegBlob(canvas: HTMLCanvasElement, quality: number): Promise<Blob> {
  return new Promise((resolve, reject) => {
    canvas.toBlob(
      (blob) => {
        if (!blob) {
          reject(new Error('Failed to encode resized image as JPEG.'));
          return;
        }
        resolve(blob);
      },
      'image/jpeg',
      quality,
    );
  });
}

/**
 * Resize an uploaded photo to at most 1024px on the longest edge and re-encode as JPEG.
 * Drawing onto a fresh canvas strips camera EXIF/GPS metadata client-side before upload.
 */
export async function resizeImageForUpload(file: File): Promise<ResizedImage> {
  if (!file.type.startsWith('image/')) {
    throw new Error('Please choose a JPEG, PNG, or WebP photo.');
  }

  let source: ImageBitmap | HTMLImageElement;
  let srcWidth: number;
  let srcHeight: number;
  let cleanup: (() => void) | null = null;

  if ('createImageBitmap' in window) {
    try {
      const bitmap = await createImageBitmap(file, { imageOrientation: 'from-image' });
      source = bitmap;
      srcWidth = bitmap.width;
      srcHeight = bitmap.height;
      cleanup = () => bitmap.close();
    } catch {
      const img = await loadFallbackImage(file);
      source = img;
      srcWidth = img.naturalWidth;
      srcHeight = img.naturalHeight;
    }
  } else {
    const img = await loadFallbackImage(file);
    source = img;
    srcWidth = img.naturalWidth;
    srcHeight = img.naturalHeight;
  }

  try {
    const scale = Math.min(1, MAX_EDGE_PX / Math.max(srcWidth, srcHeight));
    const width = Math.max(1, Math.round(srcWidth * scale));
    const height = Math.max(1, Math.round(srcHeight * scale));

    const canvas = document.createElement('canvas');
    canvas.width = width;
    canvas.height = height;
    const ctx = canvas.getContext('2d');
    if (!ctx) {
      throw new Error('Canvas 2D context is unavailable in this browser.');
    }
    ctx.drawImage(source, 0, 0, width, height);

    let blob = await canvasToJpegBlob(canvas, TARGET_JPEG_QUALITY);
    if (blob.size > MAX_CLIENT_BYTES) {
      blob = await canvasToJpegBlob(canvas, 0.72);
    }
    if (blob.size > MAX_CLIENT_BYTES) {
      throw new Error('Compressed photo is still larger than 3 MB. Try a closer crop.');
    }

    return {
      blob,
      filename: 'skin_check.jpg',
      width,
      height,
      originalBytes: file.size,
    };
  } finally {
    cleanup?.();
  }
}
