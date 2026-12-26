import type { UrgencyLevel } from '../types';

export interface LocalHistoryEntry {
  id: string;
  createdAtIso: string;
  bodyLocation: string;
  urgencyLevel: UrgencyLevel;
  topConsideration: string;
  thumbnailDataUrl: string | null;
  imageCount: number;
  note: string;
}

const DB_NAME = 'dermacortex-local-history';
const STORE_NAME = 'checks';
const DB_VERSION = 1;

function openDb(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, DB_VERSION);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains(STORE_NAME)) {
        db.createObjectStore(STORE_NAME, { keyPath: 'id' });
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error ?? new Error('IndexedDB unavailable'));
  });
}

export async function makeThumbnailDataUrl(file: File | null): Promise<string | null> {
  if (!file) return null;
  const url = URL.createObjectURL(file);
  try {
    const img = await new Promise<HTMLImageElement>((resolve, reject) => {
      const el = new Image();
      el.onload = () => resolve(el);
      el.onerror = () => reject(new Error('decode failed'));
      el.src = url;
    });
    const maxDim = 240;
    const scale = Math.min(1, maxDim / Math.max(img.width, img.height));
    const canvas = document.createElement('canvas');
    canvas.width = Math.max(1, Math.round(img.width * scale));
    canvas.height = Math.max(1, Math.round(img.height * scale));
    const ctx = canvas.getContext('2d');
    if (!ctx) return null;
    ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
    return canvas.toDataURL('image/jpeg', 0.72);
  } catch {
    return null;
  } finally {
    URL.revokeObjectURL(url);
  }
}

export async function saveHistoryEntry(entry: LocalHistoryEntry): Promise<void> {
  const db = await openDb();
  try {
    await new Promise<void>((resolve, reject) => {
      const tx = db.transaction(STORE_NAME, 'readwrite');
      tx.objectStore(STORE_NAME).put(entry);
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error ?? new Error('Failed to save history entry'));
    });
  } finally {
    db.close();
  }
}

export async function listHistoryEntries(): Promise<LocalHistoryEntry[]> {
  try {
    const db = await openDb();
    try {
      const items = await new Promise<LocalHistoryEntry[]>((resolve, reject) => {
        const tx = db.transaction(STORE_NAME, 'readonly');
        const req = tx.objectStore(STORE_NAME).getAll();
        req.onsuccess = () => resolve((req.result as LocalHistoryEntry[]) ?? []);
        req.onerror = () => reject(req.error ?? new Error('Failed to read history'));
      });
      return items.sort((a, b) => b.createdAtIso.localeCompare(a.createdAtIso));
    } finally {
      db.close();
    }
  } catch {
    return [];
  }
}

export async function deleteHistoryEntry(id: string): Promise<void> {
  const db = await openDb();
  try {
    await new Promise<void>((resolve, reject) => {
      const tx = db.transaction(STORE_NAME, 'readwrite');
      tx.objectStore(STORE_NAME).delete(id);
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error ?? new Error('Failed to delete history entry'));
    });
  } finally {
    db.close();
  }
}

export async function clearAllHistory(): Promise<void> {
  const db = await openDb();
  try {
    await new Promise<void>((resolve, reject) => {
      const tx = db.transaction(STORE_NAME, 'readwrite');
      tx.objectStore(STORE_NAME).clear();
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error ?? new Error('Failed to clear history'));
    });
  } finally {
    db.close();
  }
}
