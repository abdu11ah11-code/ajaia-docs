// Ajaia Docs frontend: plain JavaScript + Quill, no build step.
const $ = (id) => document.getElementById(id);

const state = { me: null, doc: null, saveTimer: null, dirty: false, loading: false };

// ---------------------------------------------------------------- api ----
async function api(path, options = {}) {
  const opts = { credentials: 'same-origin', ...options };
  if (opts.body && !(opts.body instanceof FormData)) {
    opts.headers = { 'Content-Type': 'application/json', ...(opts.headers || {}) };
    opts.body = JSON.stringify(opts.body);
  }
  const res = await fetch(path, opts);
  let data = null;
  try { data = await res.json(); } catch { /* empty body */ }
  if (!res.ok) {
    const msg = data && (typeof data.detail === 'string' ? data.detail
      : Array.isArray(data.detail) ? data.detail.map((d) => d.msg).join(', ') : null);
    const err = new Error(msg || `Request failed (${res.status})`);
    err.status = res.status;
    throw err;
  }
  return data;
}

function toast(msg, isError = true) {
  const t = $('toast');
  t.textContent = msg;
  t.className = 'toast' + (isError ? ' error' : '');
  clearTimeout(toast._t);
  toast._t = setTimeout(() => t.classList.add('hidden'), 3500);
}

const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

// -------------------------------------------------------------- editor ----
const quill = new Quill('#editor', {
  theme: 'snow',
  modules: { toolbar: '#toolbar' },
  placeholder: 'Start writing…',
});

quill.on('text-change', (_delta, _old, source) => {
  if (source !== 'user' || state.loading || !state.doc || state.doc.role === 'viewer') return;
  scheduleSave();
});

function setStatus(text, cls = '') {
  const el = $('save-status');
  el.textContent = text;
  el.className = 'save-status ' + cls;
}

function scheduleSave() {
  state.dirty = true;
  setStatus('Unsaved changes…');
  clearTimeout(state.saveTimer);
  state.saveTimer = setTimeout(saveContent, 800);
}

async function saveContent() {
  if (!state.doc || !state.dirty) return;
  clearTimeout(state.saveTimer);
  const docId = state.doc.id;
  setStatus('Saving…');
  try {
    const updated = await api(`/api/documents/${docId}`, { method: 'PATCH', body: { content: quill.root.innerHTML } });
    if (state.doc && state.doc.id === docId) {
      state.dirty = false;
      state.doc.updated_at = updated.updated_at;
      setStatus('All changes saved', 'ok');
    }
    loadList();
  } catch (e) {
    setStatus('Save failed – retrying', 'err');
    toast(e.message);
    state.saveTimer = setTimeout(saveContent, 3000);
  }
}

window.addEventListener('keydown', (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') { e.preventDefault(); saveContent(); }
});
window.addEventListener('beforeunload', (e) => { if (state.dirty) { e.preventDefault(); e.returnValue = ''; } });

// ---------------------------------------------------------------- auth ----
async function showLogin() {
  $('app').classList.add('hidden');
  $('login').classList.remove('hidden');
  const users = await api('/api/users');
  $('user-buttons').innerHTML = users.map((u) =>
    `<button class="user-btn" data-email="${esc(u.email)}"><b>${esc(u.name)}</b><span>${esc(u.email)}</span></button>`).join('');
}

$('user-buttons').addEventListener('click', async (e) => {
  const btn = e.target.closest('.user-btn');
  if (!btn) return;
  try {
    state.me = await api('/api/login', { method: 'POST', body: { email: btn.dataset.email } });
    startApp();
  } catch (err) { toast(err.message); }
});

$('logout').addEventListener('click', async () => {
  await saveContent();
  await api('/api/logout', { method: 'POST' });
  state.me = null; state.doc = null;
  location.hash = '';
  showLogin();
});

// ------------------------------------------------------------ doc list ----
function renderList(el, docs, shared) {
  if (!docs.length) {
    el.innerHTML = `<li class="muted small">${shared ? 'Nothing shared with you yet.' : 'No documents yet.'}</li>`;
    return;
  }
  el.innerHTML = docs.map((d) => `
    <li><a href="#/doc/${d.id}" class="${state.doc && state.doc.id === d.id ? 'active' : ''}">
      <span class="doc-title">${esc(d.title)}</span>
      <span class="doc-meta">${shared ? `${esc(d.owner_name)} · ${d.role === 'viewer' ? 'can view' : 'can edit'}` : 'Owner'}</span>
    </a></li>`).join('');
}

async function loadList() {
  try {
    const { owned, shared } = await api('/api/documents');
    renderList($('owned-list'), owned, false);
    renderList($('shared-list'), shared, true);
  } catch (e) {
    if (e.status === 401) return showLogin();
    toast(e.message);
  }
}

$('new-doc').addEventListener('click', async () => {
  try {
    const doc = await api('/api/documents', { method: 'POST', body: { title: 'Untitled document' } });
    location.hash = `#/doc/${doc.id}`;
    setTimeout(() => $('title').select(), 100);
  } catch (e) { toast(e.message); }
});

$('import-file').addEventListener('change', async (e) => {
  const file = e.target.files[0];
  e.target.value = '';
  if (!file) return;
  const ext = file.name.slice(file.name.lastIndexOf('.')).toLowerCase();
  if (!['.txt', '.md', '.docx'].includes(ext)) return toast('Unsupported file type. Use .txt, .md or .docx.');
  if (file.size > 2_000_000) return toast('File is too large (limit 2 MB).');
  const form = new FormData();
  form.append('file', file);
  try {
    const doc = await api('/api/documents/import', { method: 'POST', body: form });
    toast(`Imported “${doc.title}”`, false);
    location.hash = `#/doc/${doc.id}`;
  } catch (err) { toast(err.message); }
});

// ------------------------------------------------------------ open doc ----
async function openDoc(id) {
  await saveContent();
  try {
    const doc = await api(`/api/documents/${id}`);
    state.doc = doc;
    state.loading = true;
    quill.setContents([]);
    quill.clipboard.dangerouslyPasteHTML(0, doc.content || '', 'api');
    quill.history.clear();
    state.loading = false;
    state.dirty = false;

    const isOwner = doc.role === 'owner';
    quill.enable(doc.role !== 'viewer');
    $('toolbar').classList.toggle('disabled', doc.role === 'viewer');
    $('title').value = doc.title;
    $('title').disabled = !isOwner;
    $('title').title = isOwner ? 'Rename document' : 'Only the owner can rename';
    $('role-badge').textContent = isOwner ? 'Owner' : doc.role === 'editor' ? 'Shared · can edit' : 'Shared · view only';
    $('role-badge').className = 'badge ' + doc.role;
    $('owner-line').textContent = isOwner
      ? (doc.shares.length ? `Shared with ${doc.shares.map((s) => s.name).join(', ')}` : 'Only you have access')
      : `Owned by ${doc.owner.name} (${doc.owner.email})`;
    $('share-btn').classList.toggle('hidden', !isOwner);
    $('delete-btn').classList.toggle('hidden', !isOwner);
    setStatus(doc.role === 'viewer' ? 'Read-only' : 'All changes saved', 'ok');
    $('empty').classList.add('hidden');
    $('doc-view').classList.remove('hidden');
    loadList();
  } catch (e) {
    if (e.status === 401) return showLogin();
    toast(e.message);
    state.doc = null;
    location.hash = '';
  }
}

function closeDoc() {
  state.doc = null;
  $('doc-view').classList.add('hidden');
  $('empty').classList.remove('hidden');
  loadList();
}

async function saveTitle() {
  if (!state.doc || state.doc.role !== 'owner') return;
  const title = $('title').value.trim();
  if (!title) { $('title').value = state.doc.title; return toast('Title cannot be empty.'); }
  if (title === state.doc.title) return;
  try {
    const doc = await api(`/api/documents/${state.doc.id}`, { method: 'PATCH', body: { title } });
    state.doc.title = doc.title;
    setStatus('Renamed', 'ok');
    loadList();
  } catch (e) { toast(e.message); $('title').value = state.doc.title; }
}
$('title').addEventListener('blur', saveTitle);
$('title').addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); $('title').blur(); } });

$('delete-btn').addEventListener('click', async () => {
  if (!state.doc || !confirm(`Delete “${state.doc.title}”? This cannot be undone.`)) return;
  try {
    await api(`/api/documents/${state.doc.id}`, { method: 'DELETE' });
    state.dirty = false;
    location.hash = '';
    toast('Document deleted', false);
  } catch (e) { toast(e.message); }
});

// ------------------------------------------------------------- sharing ----
async function renderShares() {
  $('share-title').textContent = state.doc.title;
  $('share-list').innerHTML = `<li><b>${esc(state.me.name)}</b> <span class="muted">${esc(state.me.email)}</span><span class="badge owner">Owner</span></li>` +
    state.doc.shares.map((s) => `
      <li><b>${esc(s.name)}</b> <span class="muted">${esc(s.email)}</span>
        <span class="badge ${s.role}">${s.role === 'viewer' ? 'Can view' : 'Can edit'}</span>
        <button type="button" class="link danger-text" data-remove="${s.user_id}">Remove</button></li>`).join('');
}

$('share-btn').addEventListener('click', async () => {
  const users = await api('/api/users');
  $('user-emails').innerHTML = users.filter((u) => u.id !== state.me.id).map((u) => `<option value="${esc(u.email)}">${esc(u.name)}</option>`).join('');
  $('share-error').textContent = '';
  $('share-email').value = '';
  renderShares();
  $('share-dialog').showModal();
});

$('share-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  $('share-error').textContent = '';
  try {
    state.doc = { ...state.doc, ...(await api(`/api/documents/${state.doc.id}/shares`, {
      method: 'POST', body: { email: $('share-email').value, role: $('share-role').value },
    })) };
    $('share-email').value = '';
    renderShares();
    openDocHeaderRefresh();
  } catch (err) { $('share-error').textContent = err.message; }
});

$('share-list').addEventListener('click', async (e) => {
  const uid = e.target.dataset.remove;
  if (!uid) return;
  try {
    state.doc = { ...state.doc, ...(await api(`/api/documents/${state.doc.id}/shares/${uid}`, { method: 'DELETE' })) };
    renderShares();
    openDocHeaderRefresh();
  } catch (err) { $('share-error').textContent = err.message; }
});

$('share-close').addEventListener('click', () => $('share-dialog').close());

function openDocHeaderRefresh() {
  $('owner-line').textContent = state.doc.shares.length
    ? `Shared with ${state.doc.shares.map((s) => s.name).join(', ')}` : 'Only you have access';
}

// -------------------------------------------------------------- router ----
function route() {
  const m = location.hash.match(/^#\/doc\/(\d+)$/);
  if (m) openDoc(Number(m[1])); else closeDoc();
}
window.addEventListener('hashchange', route);

async function startApp() {
  $('login').classList.add('hidden');
  $('app').classList.remove('hidden');
  $('me-name').textContent = `${state.me.name}`;
  await loadList();
  route();
}

(async function init() {
  try {
    state.me = await api('/api/me');
    startApp();
  } catch {
    showLogin();
  }
})();
