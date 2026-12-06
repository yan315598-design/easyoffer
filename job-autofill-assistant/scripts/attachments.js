// IndexedDB 仅在 background 访问；使用不可变 ID，失败时原引用仍然有效。
const attachmentStore = {
  async run(mode, operation) {
    const db = await new Promise((resolve, reject) => {
      const request = indexedDB.open('capybara-attachments', 1);
      request.onupgradeneeded = () => request.result.createObjectStore('files', { keyPath: 'id' });
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error);
    });
    try {
      return await new Promise((resolve, reject) => {
        const transaction = db.transaction('files', mode);
        const request = operation(transaction.objectStore('files'));
        transaction.oncomplete = () => resolve(request?.result);
        transaction.onerror = transaction.onabort = () => reject(transaction.error || new Error('附件存储失败'));
      });
    } finally { db.close(); }
  },
  get(id) { return this.run('readonly', store => store.get(id)); },
  put(file) { return this.run('readwrite', store => store.put(file)); },
  remove(id) { return this.run('readwrite', store => store.delete(id)); },
  all() { return this.run('readonly', store => store.getAll()); },
  async checksum(blob) {
    if (!globalThis.crypto?.subtle) return undefined;
    const hash = await crypto.subtle.digest('SHA-256', await blob.arrayBuffer());
    return Array.from(new Uint8Array(hash), b => b.toString(16).padStart(2, '0')).join('');
  },
  async matches(left, right) {
    if (!right || left.size !== right.size) return false;
    const chunk = 1024 * 1024;
    for (let offset = 0; offset < left.size; offset += chunk) {
      const [a,b] = await Promise.all([left,right].map(async blob => new Uint8Array(await blob.slice(offset, offset + chunk).arrayBuffer())));
      if (a.some((v,i) => v !== b[i])) return false;
    }
    return true;
  },
  decode(file) {
    if (!file || typeof file.name !== 'string' || !file.name.trim() || typeof file.dataUrl !== 'string') throw new Error('附件格式不正确');
    const match = file.dataUrl.match(/^data:([^;,]*);base64,([A-Za-z0-9+/]*={0,2})$/);
    if (!match || match[2].length % 4) throw new Error('附件内容不是有效的 base64');
    const chunks = [];
    const base64 = match[2];
    for (let offset = 0; offset < base64.length; offset += 262144) {
      const binary = atob(base64.slice(offset, offset + 262144));
      const bytes = new Uint8Array(binary.length);
      for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
      chunks.push(bytes);
    }
    const blob = new Blob(chunks, { type: match[1] || 'application/octet-stream' });
    if (file.size != null && file.size !== blob.size) throw new Error('附件大小核对失败');
    return blob;
  },
  async encode(file) {
    // Multiples of three let each independent chunk join without internal padding.
    const parts = [];
    const size = 3 * 262144;
    for (let pos = 0; pos < file.blob.size; pos += size) {
      const bytes = new Uint8Array(await file.blob.slice(pos, pos + size).arrayBuffer());
      let binary = '';
      for (let i = 0; i < bytes.length; i += 8192) binary += String.fromCharCode(...bytes.subarray(i,i+8192));
      parts.push(btoa(binary));
    }
    return { id: file.id, name: file.name, type: file.blob.type, size: file.blob.size, dataUrl: `data:${file.blob.type};base64,${parts.join('')}` };
  }
};
