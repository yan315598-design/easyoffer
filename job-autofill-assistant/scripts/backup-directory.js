// The extension pages and service worker share this database by extension origin.
const backupDirectory = {
  async access(mode, operation) {
    const db = await new Promise((resolve, reject) => {
      const request = indexedDB.open('easyoffer-backup-directory', 1);
      request.onupgradeneeded = () => request.result.createObjectStore('handles');
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error);
    });
    try {
      return await new Promise((resolve, reject) => {
        const transaction = db.transaction('handles', mode);
        const request = operation(transaction.objectStore('handles'));
        transaction.oncomplete = () => resolve(request.result);
        transaction.onerror = transaction.onabort = () => reject(transaction.error);
      });
    } finally { db.close(); }
  },
  get() { return this.access('readonly', store => store.get('directory')); },
  set(handle) { return this.access('readwrite', store => store.put(handle, 'directory')); },
  clear() { return this.access('readwrite', store => store.delete('directory')); },
  async retention(handle) {
    const policy = await this.access('readonly', store => store.get('retention'));
    return policy && await handle.isSameEntry(policy.directory) ? policy.keep : 0;
  },
  setRetention(directory, keep) {
    if (![0,5,10,20].includes(keep)) throw new Error('快照保留数量无效');
    return this.access('readwrite', store => store.put({ directory, keep }, 'retention'));
  },
  // Keep large files in the extension origin. Runtime messages only carry their opaque key.
  async stage(blob) {
    await this.clearExpiredTransfers();
    const token = `transfer:${Date.now()}:${crypto.randomUUID()}`;
    await this.access('readwrite', store => store.put(blob, token));
    return token;
  },
  async openTransfer(token) {
    if (!/^transfer:\d{13}:[\da-f-]{36}$/.test(token)) throw new Error('无效的备份传输标识');
    const file = await this.access('readonly', store => store.get(token));
    if (!(file instanceof Blob)) throw new Error('备份文件已失效，请重新选择文件');
    return file;
  },
  discard(token) { return this.access('readwrite', store => store.delete(token)); },
  clearExpiredTransfers() {
    return this.access('readwrite', store => store.delete(IDBKeyRange.bound('transfer:', `transfer:${Date.now() - 86400000}:\uffff`)));
  },
  filename() { return `easyoffer-${new Date().toISOString().replace(/[:.]/g, '-')}-${crypto.randomUUID().slice(0, 8)}.json`; },
  isSnapshot(name) { return /^easyoffer-\d{4}-\d{2}-\d{2}T[\d-]+Z-[\da-f]{8}\.json$/.test(name); },
  async list(handle) {
    const files = [];
    for await (const entry of handle.values()) if (entry.kind === 'file' && this.isSnapshot(entry.name)) files.push(entry);
    return files.sort((a,b) => b.name.localeCompare(a.name));
  },
  async trim(handle, keep) {
    if (![5, 10, 20].includes(keep)) return 0;
    const files = (await this.list(handle)).slice(keep);
    for (const file of files) await handle.removeEntry(file.name);
    return files.length;
  },
  async write(handle, data) {
    const name = this.filename();
    const file = await handle.getFileHandle(name, { create: true });
    let writer;
    try {
      const expected = new Blob([data], { type: 'application/json' });
      writer = await file.createWritable();
      await writer.write(expected);
      await writer.close();
      const actual = await file.getFile();
      if (actual.size !== expected.size) throw new Error('备份文件未通过写入核对');
      const chunk = 1024 * 1024;
      for (let offset = 0; offset < actual.size; offset += chunk) {
        const [written, source] = await Promise.all([actual, expected].map(async blob => new Uint8Array(await blob.slice(offset, offset + chunk).arrayBuffer())));
        if (written.some((b, i) => b !== source[i])) throw new Error('备份文件未通过写入核对');
      }
      return name;
    } catch (error) {
      try { await writer?.abort(); } catch {}
      try { await handle.removeEntry(name); } catch {}
      throw error;
    }
  }
};
