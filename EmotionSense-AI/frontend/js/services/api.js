(() => {
  const API_BASE = `${location.protocol}//${location.host}/api/v1`;
  const tokenKey = 'emotionSenseAccessToken';
  const userKey = 'emotionSenseUser';

  // Frontend page allowlist. No page is exclusively for analysts today;
  // administrators share the workspace pages plus the administration section.
  const ADMIN_PAGES = new Set(['users_management.html', 'datasets_management.html', 'model_center.html', 'activity_logs.html']);
  const ANALYST_PAGES = new Set();

  const currentPage = () => location.pathname.split('/').pop() || '';
  const cachedRole = () => {
    try { return JSON.parse(sessionStorage.getItem(userKey) || 'null')?.role || null; }
    catch (_) { return null; }
  };

  function clearSession() {
    sessionStorage.removeItem(tokenKey);
    sessionStorage.removeItem(userKey);
    window.EmotionSensePrefs?.forGuest();
  }

  function loginRedirectPath() {
    return location.pathname.includes('/pages/') ? '../index.html' : '/index.html';
  }

  function formatErrorDetail(detail, fallback) {
    if (!detail) return fallback;
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail)) {
      const msgs = detail.map((d) => {
        if (!d) return '';
        if (typeof d === 'string') return d;
        const msg = d.msg || d.message || '';
        const loc = Array.isArray(d.loc) ? d.loc.filter(x => x !== 'body' && x !== 'query' && x !== 'path') : [];
        const field = loc.length ? String(loc[loc.length - 1]).replace(/_/g, ' ') : '';
        if (msg && field) return `${field}: ${msg}`;
        return msg;
      }).filter(Boolean);
      return msgs.length ? Array.from(new Set(msgs)).join('. ') : fallback;
    }
    if (typeof detail === 'object') return detail.msg || detail.message || fallback;
    return fallback;
  }

  async function request(path, options = {}) {
    const headers = new Headers(options.headers || {});
    const token = sessionStorage.getItem(tokenKey);
    if (token) headers.set('Authorization', `Bearer ${token}`);
    if (options.body && !(options.body instanceof FormData)) headers.set('Content-Type', 'application/json');
    const response = await fetch(`${API_BASE}${path}`, {...options, headers});
    if (!response.ok) {
      let message = `Request failed (${response.status})`;
      try { const body = await response.json(); message = formatErrorDetail(body.detail, message); } catch (_) {}
      if (response.status === 401) {
        clearSession();
        const protectedPage = location.pathname.includes('/pages/') && !location.pathname.endsWith('/register.html');
        const isAuthRequest = path.startsWith('/auth/login') || path.startsWith('/auth/register');
        // Expired/invalid token on a protected page: send the user to sign in.
        if (protectedPage && !isAuthRequest) {
          try { sessionStorage.setItem('emotionSenseAuthNotice', 'sessionExpired'); } catch (_) {}
          location.replace(loginRedirectPath());
        }
      }
      const error = new Error(message); error.status = response.status; throw error;
    }
    const type = response.headers.get('content-type') || '';
    return type.includes('application/json') ? response.json() : response.blob();
  }

  function canAccessPage(role, page = currentPage()) {
    const name = page.includes('/') ? page.split('/').pop() : page;
    if (ADMIN_PAGES.has(name)) return role === 'admin';
    if (ANALYST_PAGES.has(name)) return role === 'analyst';
    return role === 'admin' || role === 'analyst';
  }

  // Call only with a role verified by GET /api/v1/auth/me; never trust sessionStorage for grants.
  function applyRole(role) {
    document.body.dataset.role = role;
    document.querySelectorAll('[data-admin-only],[data-admin-section]').forEach(el => { el.hidden = role !== 'admin'; });
    document.querySelectorAll('[data-analyst-only],[data-analyst-section]').forEach(el => { el.hidden = role !== 'analyst'; });
    return canAccessPage(role);
  }

  window.EmotionSenseAPI = {
    request,
    ADMIN_PAGES,
    ANALYST_PAGES,
    canAccessPage,
    applyRole,
    login: async (email,password) => { const result = await request('/auth/login',{method:'POST',body:JSON.stringify({email,password})}); sessionStorage.setItem(tokenKey,result.access_token); sessionStorage.setItem(userKey,JSON.stringify(result.user)); window.EmotionSensePrefs?.apply(window.EmotionSensePrefs.read(), { source: 'login' }); return result.user; },
    register: (payload) => request('/auth/register',{method:'POST',body:JSON.stringify(payload)}),
    me: () => request('/auth/me'),
    analyze: (text) => request('/analysis',{method:'POST',body:JSON.stringify({text})}),
    batch: (texts) => request('/analysis/batch',{method:'POST',body:JSON.stringify({texts})}),
    upload: (file,textColumn) => { const form = new FormData(); form.append('file',file); if(textColumn)form.append('text_column',textColumn); return request('/analysis/upload',{method:'POST',body:form}); },
    history: (query='') => request(`/history${query}`), dashboard: () => request('/dashboard'), analytics: (days=30) => request(`/analytics?days=${days}`),
    settings: () => request('/settings'), saveSettings: (data) => request('/settings',{method:'PUT',body:JSON.stringify(data)}),
    profile: () => request('/profile'),
    updateProfile: (data) => request('/profile',{method:'PATCH',body:JSON.stringify(data)}),
    uploadAvatar: (file) => { const form=new FormData(); form.append('file',file); return request('/profile/avatar',{method:'POST',body:form}); },
    deleteAvatar: () => request('/profile/avatar',{method:'DELETE'}),
    reportSummary: (start='',end='') => { const q=new URLSearchParams();if(start)q.set('start',start);if(end)q.set('end',end);return request(`/reports/summary${q.toString()?'?'+q:''}`); },
    exportReport: async (format='csv',start='',end='') => { const q=new URLSearchParams({format});if(start)q.set('start',start);if(end)q.set('end',end);return request(`/reports/export?${q}`); }, logout: () => { clearSession(); try { sessionStorage.removeItem('emotionSenseAuthNotice'); } catch (_) {} location.replace('/index.html'); }
  };
  const protectedPage = location.pathname.includes('/pages/') && !location.pathname.endsWith('/register.html');
  if (protectedPage) {
    if (!sessionStorage.getItem(tokenKey)) location.replace('../index.html');
    // Fail closed immediately if cached role already denies this page; cached admin role is never trusted to grant access.
    else if (cachedRole() && !canAccessPage(cachedRole())) location.replace('dashboard.html');
  }

  // When the user logs out and then presses browser Back, bfcache may restore a protected page.
  // Re-check auth on pageshow so a stale protected page is never shown.
  window.addEventListener('pageshow', (event) => {
    if (!protectedPage) return;
    const token = sessionStorage.getItem(tokenKey);
    if (!token) { location.replace('../index.html'); return; }
    // If restored from bfcache, force a fresh role check by reloading the page.
    if (event.persisted) { location.replace(location.href); }
  });
})();
