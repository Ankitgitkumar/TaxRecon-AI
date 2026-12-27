// Thin fetch wrapper around the FastAPI backend (always same-origin /api).
// The session is an httpOnly cookie (gst_session). credentials: 'include' sends it.
// The API also accepts the same token as Authorization: Bearer.

let onUnauthorized = () => {}

export function setUnauthorizedHandler(handler) {
  onUnauthorized = handler
}

async function request(path, options = {}) {
  const response = await fetch(`/api${path}`, { credentials: 'include', ...options })
  if (response.status === 204) return null
  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`
    try {
      const body = await response.json()
      if (body.detail) detail = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail)
    } catch {
      // response had no JSON body; keep the status text
    }
    if (response.status === 401 && path !== '/auth/login' && path !== '/auth/register') onUnauthorized()
    const error = new Error(detail)
    error.status = response.status
    throw error
  }
  return response.json()
}

const json = (method, body) => ({
  method,
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
})

export const api = {
  health: () => request('/health'),
  me: () => request('/me'),
  register: (body) => request('/auth/register', json('POST', body)),
  login: (body) => request('/auth/login', json('POST', body)),
  logout: () => request('/auth/logout', { method: 'POST' }),
  listRuns: () => request('/runs'),
  createRun: (formData) => request('/runs', { method: 'POST', body: formData }),
  createSampleRun: () => request('/runs/sample', { method: 'POST' }),
  getRun: (runId) => request(`/runs/${runId}`),
  getInvoices: (runId) => request(`/runs/${runId}/invoices`),
  updateInvoice: (runId, invoiceId, changes) => request(`/runs/${runId}/invoices/${invoiceId}`, json('PATCH', changes)),
  continueRun: (runId) => request(`/runs/${runId}/continue`, { method: 'POST' }),
  getResults: (runId) => request(`/runs/${runId}/results`),
  getReport: (runId) => request(`/runs/${runId}/report`),
  getEmails: (runId) => request(`/runs/${runId}/emails`),
  updateEmail: (emailId, changes) => request(`/emails/${emailId}`, json('PUT', changes)),
  approveEmail: (emailId) => request(`/emails/${emailId}/approve`, { method: 'POST' }),
  resumeRun: (runId) => request(`/runs/${runId}/resume`, { method: 'POST' }),
  csvUrl: (runId) => `/api/runs/${runId}/report.csv`,
}
