export type TicketDraftPayload = {
  title: string;
  description: string;
  category: string;
  priority: string;
  location_scope: "flat" | "common_area";
  location_label: string;
};

export type OfflineTicketDraft = {
  id: string;
  userId: string;
  idempotencyKey: string;
  payload: TicketDraftPayload;
  createdAt: number;
  lastError?: string;
};

const DATABASE = "beamline-offline";
const STORE = "ticket-drafts";
const VERSION = 1;
const MAX_AGE_MS = 7 * 24 * 60 * 60 * 1000;

function openDatabase(): Promise<IDBDatabase> {
  if (typeof indexedDB === "undefined") {
    return Promise.reject(new Error("This browser does not support secure local draft storage."));
  }
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(DATABASE, VERSION);
    request.onupgradeneeded = () => {
      const db = request.result;
      if (!db.objectStoreNames.contains(STORE)) {
        const store = db.createObjectStore(STORE, { keyPath: "id" });
        store.createIndex("userId", "userId", { unique: false });
        store.createIndex("createdAt", "createdAt", { unique: false });
      }
    };
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error || new Error("Unable to open local draft storage."));
  });
}

export async function listOfflineTicketDrafts(userId: string): Promise<OfflineTicketDraft[]> {
  const db = await openDatabase();
  try {
    return await new Promise((resolve, reject) => {
      const tx = db.transaction(STORE, "readwrite");
      const store = tx.objectStore(STORE);
      const request = store.index("userId").getAll(userId);
      request.onsuccess = () => {
        const now = Date.now();
        const drafts = (request.result as OfflineTicketDraft[]);
        const current = drafts.filter(draft => now - draft.createdAt <= MAX_AGE_MS);
        drafts.filter(draft => now - draft.createdAt > MAX_AGE_MS).forEach(draft => store.delete(draft.id));
        resolve(current.sort((a, b) => a.createdAt - b.createdAt));
      };
      request.onerror = () => reject(request.error || new Error("Unable to read saved complaint drafts."));
      tx.onerror = () => reject(tx.error || new Error("Unable to read saved complaint drafts."));
    });
  } finally {
    db.close();
  }
}

export async function saveOfflineTicketDraft(
  userId: string,
  idempotencyKey: string,
  payload: TicketDraftPayload,
): Promise<OfflineTicketDraft> {
  const db = await openDatabase();
  const draft: OfflineTicketDraft = {
    id: idempotencyKey,
    userId,
    idempotencyKey,
    payload,
    createdAt: Date.now(),
  };
  try {
    await new Promise<void>((resolve, reject) => {
      const tx = db.transaction(STORE, "readwrite");
      tx.objectStore(STORE).put(draft);
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error || new Error("Unable to save the complaint on this device."));
      tx.onabort = () => reject(tx.error || new Error("Unable to save the complaint on this device."));
    });
    return draft;
  } finally {
    db.close();
  }
}

export async function updateOfflineTicketDraftError(id: string, message: string): Promise<void> {
  const db = await openDatabase();
  try {
    await new Promise<void>((resolve, reject) => {
      const tx = db.transaction(STORE, "readwrite");
      const store = tx.objectStore(STORE);
      const request = store.get(id);
      request.onsuccess = () => {
        const draft = request.result as OfflineTicketDraft | undefined;
        if (draft) store.put({ ...draft, lastError: message });
      };
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error || new Error("Unable to update the local complaint draft."));
    });
  } finally {
    db.close();
  }
}

export async function deleteOfflineTicketDraft(id: string): Promise<void> {
  const db = await openDatabase();
  try {
    await new Promise<void>((resolve, reject) => {
      const tx = db.transaction(STORE, "readwrite");
      tx.objectStore(STORE).delete(id);
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error || new Error("Unable to remove the local complaint draft."));
    });
  } finally {
    db.close();
  }
}
