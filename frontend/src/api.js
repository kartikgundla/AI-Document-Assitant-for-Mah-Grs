// Simulates the FastAPI backend endpoints for searching GRs, asking questions, and summarizing.
// Reads from mockGrs.js and returns the exact JSON shapes specified in docs/data-format.md.
// Swap these functions with real fetch calls once the Python backend is connected.

import { MOCK_GRS } from './data/mockGrs';

const delay = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

/**
 * Search mock GR register by query, department, year, and language.
 * Mirrors planned GET /grs endpoint.
 */
export async function searchGrs({ query = '', department = 'All departments', year = 'Year', language = 'all' } = {}) {
  await delay(120);
  const q = query.trim().toLowerCase();

  return MOCK_GRS.filter((gr) => {
    if (department !== 'All departments' && gr.department !== department) return false;
    if (year !== 'Year' && !gr.gr_date.startsWith(year)) return false;
    if (language !== 'all' && gr.language !== language) return false;

    if (!q) return true;
    const haystack = [
      gr.gr_id,
      gr.gr_number,
      gr.gr_number_ascii,
      gr.short_title,
      gr.subject,
      gr.subject_en,
      gr.department,
      gr.department_mr,
      gr.display_date,
    ]
      .filter(Boolean)
      .join(' ')
      .toLowerCase();

    return haystack.includes(q);
  });
}

/**
 * Fetch a single GR record by ID.
 */
export async function getGrById(grId) {
  return MOCK_GRS.find((g) => g.gr_id === grId) || null;
}

/**
 * Ask a question against a specific GR.
 * Returns a response following docs/data-format.md POST /ask contract.
 */
export async function askGrQuestion({ question, grId }) {
  await delay(420);
  const gr = MOCK_GRS.find((g) => g.gr_id === grId);
  if (!gr) {
    return { status: 'error', message: 'Selected GR could not be found.' };
  }

  const qLower = question.trim().toLowerCase();
  if (!qLower) {
    return { status: 'error', message: 'Please enter a question.' };
  }

  let bestMatch = null;
  let bestScore = 0;

  for (const entry of gr.qa_entries) {
    let score = 0;
    for (const kw of entry.keywords) {
      if (qLower.includes(kw.toLowerCase())) {
        score += kw.length > 4 ? 2 : 1;
      }
    }
    if (score > bestScore) {
      bestScore = score;
      bestMatch = entry;
    }
  }

  // If the user asks about something clearly outside the GR, return not_found
  if (!bestMatch || bestScore === 0) {
    return {
      status: 'not_found',
      answer: null,
      citations: [],
    };
  }

  return {
    status: 'ok',
    answer: bestMatch.answer,
    language: bestMatch.language,
    citations: bestMatch.citations.map((c) => ({
      gr_id: gr.gr_id,
      gr_number: gr.gr_number,
      page: c.page,
      paragraph: c.paragraph,
      quote: c.quote,
      verified: true,
      highlight: c.highlight,
    })),
  };
}

/**
 * Get page-linked summary points for a GR (mirrors POST /summarize).
 */
export async function summarizeGr(grId) {
  await delay(200);
  const gr = MOCK_GRS.find((g) => g.gr_id === grId);
  if (!gr) return { gr_id: grId, points: [] };
  return {
    gr_id: gr.gr_id,
    points: gr.summary_points,
  };
}
