// Talks to the FastAPI backend (via the Vite proxy: /api -> http://localhost:8000).
// Response shapes follow docs/data-format.md. GR records from the backend are
// normalised so the UI always gets the fields it expects.

const API_BASE = import.meta.env.VITE_API_BASE || '/api';

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

function formatDate(iso) {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || '');
  if (!m) return iso || '';
  return `${m[3]} ${MONTHS[Number(m[2]) - 1] || m[2]} ${m[1]}`;
}

function makeShortTitle(r) {
  const subject = (r.subject || '').trim();
  if (subject) return subject.length > 60 ? `${subject.slice(0, 57)}…` : subject;
  return r.gr_number || String(r.gr_id);
}

function normalizeGr(r) {
  const id = String(r.gr_id);
  return {
    ...r,
    gr_id: id,
    gr_number: r.gr_number || id,
    gr_number_ascii: r.gr_number_ascii || r.gr_number || id,
    gr_date: r.gr_date || '',
    display_date: r.display_date || formatDate(r.gr_date),
    department: r.department || '',
    department_mr: r.department_mr || r.department || '',
    subject: r.subject || '',
    subject_en: r.subject_en || '',
    short_title: r.short_title || makeShortTitle(r),
    language: r.language || 'mr',
    num_pages: r.num_pages || 1,
    pdf_path: `${API_BASE}/grs/${id}/pdf`,
    suggested_questions: r.suggested_questions || [],
    summary_points: r.summary_points || [],
  };
}

async function getJson(path) {
  const res = await fetch(`${API_BASE}${path}`);
  if (!res.ok) throw new Error(`HTTP ${res.status} for ${path}`);
  return res.json();
}

/** GET /grs : every GR in the register (throws if the backend is unreachable). */
export async function listGrs() {
  const items = await getJson('/grs');
  return items.map(normalizeGr);
}

/** GET /grs?query=&department=&year=&language= */
export async function searchGrs({ query = '', department = 'All departments', year = 'Year', language = 'all' } = {}) {
  const params = new URLSearchParams();
  if (query.trim()) params.set('query', query.trim());
  if (department !== 'All departments') params.set('department', department);
  if (year !== 'Year') params.set('year', year);
  if (language !== 'all') params.set('language', language);
  try {
    const items = await getJson(`/grs?${params.toString()}`);
    return items.map(normalizeGr);
  } catch (err) {
    console.error('searchGrs failed:', err);
    return [];
  }
}

/** GET /search : GRs whose text matches, with the page and a snippet */
export async function searchGrContent({ query, department = 'All departments', year = 'Year', language = 'all', translate = false }) {
  const params = new URLSearchParams({ query: query.trim() });
  if (department !== 'All departments') params.set('department', department);
  if (year !== 'Year') params.set('year', year);
  if (language !== 'all') params.set('language', language);
  if (translate) params.set('translate', 'true');
  try {
    const items = await getJson(`/search?${params.toString()}`);
    return items.map(normalizeGr);
  } catch (err) {
    console.error('searchGrContent failed:', err);
    return [];
  }
}

/** GET /grs/{id} */
export async function getGrById(grId) {
  try {
    return normalizeGr(await getJson(`/grs/${encodeURIComponent(grId)}`));
  } catch {
    return null;
  }
}

/** Department and year options for the Home page filters, built from the real register. */
export async function getFilterOptions() {
  const grs = await listGrs();
  const departments = [...new Set(grs.map((g) => g.department).filter(Boolean))].sort();
  const years = [...new Set(grs.map((g) => g.gr_date.slice(0, 4)).filter(Boolean))].sort().reverse();
  return { departments: ['All departments', ...departments], years: ['Year', ...years] };
}

/** POST /ask : { status: 'ok' | 'not_found' | 'error', answer, language, citations, message } */
export async function askGrQuestion({ question, grId, language = 'auto' }) {
  try {
    const res = await fetch(`${API_BASE}/ask`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question: question.trim(), gr_id: grId || null, language }),
    });
    if (!res.ok) {
      return {
        status: 'error',
        message:
          res.status === 422
            ? 'Please enter a question of up to 1000 characters.'
            : 'The server had a problem. Please try again.',
      };
    }
    return await res.json();
  } catch (err) {
    console.error('askGrQuestion failed:', err);
    return { status: 'error', message: 'Cannot reach the server. Is the backend running on port 8000?' };
  }
}

/** POST /summarize : { gr_id, points: [{ text, page }] } (empty until summaries.json is built) */
export async function summarizeGr(grId) {
  try {
    const res = await fetch(`${API_BASE}/summarize`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ gr_id: grId }),
    });
    if (!res.ok) return { gr_id: grId, points: [] };
    return await res.json();
  } catch {
    return { gr_id: grId, points: [] };
  }
}