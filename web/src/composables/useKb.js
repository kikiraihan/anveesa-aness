import { ref } from 'vue'

const BASE = '/api'

export function useKb() {
  const kbs = ref([])
  const loading = ref(false)
  const error = ref(null)

  async function fetchKbs() {
    loading.value = true
    error.value = null
    try {
      const res = await fetch(`${BASE}/kb`)
      if (!res.ok) throw new Error(await res.text())
      kbs.value = await res.json()
    } catch (e) {
      error.value = e.message
    } finally {
      loading.value = false
    }
  }

  async function createKb(name, description = '') {
    const res = await fetch(`${BASE}/kb`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, description: description || null }),
    })
    if (!res.ok) {
      const body = await res.json().catch(() => ({}))
      throw new Error(body.detail || res.statusText)
    }
    const kb = await res.json()
    kbs.value.unshift(kb)
    return kb
  }

  async function deleteKb(id) {
    const res = await fetch(`${BASE}/kb/${id}`, { method: 'DELETE' })
    if (!res.ok) throw new Error(res.statusText)
    kbs.value = kbs.value.filter((k) => k.id !== id)
  }

  async function ingestFiles(kbId, files) {
    const form = new FormData()
    for (const f of files) form.append('files', f)
    const res = await fetch(`${BASE}/kb/${kbId}/ingest`, { method: 'POST', body: form })
    if (!res.ok) {
      const body = await res.json().catch(() => ({}))
      throw new Error(body.detail || res.statusText)
    }
    return res.json()
  }

  async function pollJob(kbId, jobId) {
    const res = await fetch(`${BASE}/kb/${kbId}/ingest/${jobId}`)
    if (!res.ok) throw new Error(res.statusText)
    return res.json()
  }

  return { kbs, loading, error, fetchKbs, createKb, deleteKb, ingestFiles, pollJob }
}
