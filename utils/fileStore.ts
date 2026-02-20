const DB_NAME = 'aetherfile_local_files';
const STORE_NAME = 'files';
const DB_VERSION = 1;

const hasIndexedDB = () => typeof window !== 'undefined' && 'indexedDB' in window;

const openDatabase = (): Promise<IDBDatabase> => {
  return new Promise((resolve, reject) => {
    if (!hasIndexedDB()) {
      reject(new Error('IndexedDB is not available.'));
      return;
    }

    const request = window.indexedDB.open(DB_NAME, DB_VERSION);

    request.onupgradeneeded = () => {
      const db = request.result;
      if (!db.objectStoreNames.contains(STORE_NAME)) {
        db.createObjectStore(STORE_NAME);
      }
    };

    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error || new Error('Failed to open IndexedDB.'));
  });
};

const withStore = async <T>(
  mode: IDBTransactionMode,
  action: (store: IDBObjectStore) => Promise<T>
): Promise<T> => {
  const db = await openDatabase();
  try {
    const transaction = db.transaction(STORE_NAME, mode);
    const store = transaction.objectStore(STORE_NAME);
    return await action(store);
  } finally {
    db.close();
  }
};

export const putStoredFileBlob = async (fileId: string, fileBlob: Blob): Promise<void> => {
  await withStore('readwrite', (store) => {
    return new Promise<void>((resolve, reject) => {
      const request = store.put(fileBlob, fileId);
      request.onsuccess = () => resolve();
      request.onerror = () => reject(request.error || new Error('Failed to persist file blob.'));
    });
  });
};

export const getStoredFileBlob = async (fileId: string): Promise<Blob | null> => {
  return withStore('readonly', (store) => {
    return new Promise<Blob | null>((resolve, reject) => {
      const request = store.get(fileId);
      request.onsuccess = () => {
        const result = request.result;
        if (result instanceof Blob) {
          resolve(result);
          return;
        }
        resolve(null);
      };
      request.onerror = () => reject(request.error || new Error('Failed to read file blob.'));
    });
  });
};
