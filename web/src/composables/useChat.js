import { ref } from 'vue'

const BASE = '/api'

export function useChat() {
  const messages = ref([])
  const conversationId = ref(null)
  const sending = ref(false)
  const error = ref(null)

  function reset() {
    messages.value = []
    conversationId.value = null
    error.value = null
  }

  async function send(kbId, text) {
    if (!text.trim() || sending.value) return

    messages.value.push({ _id: Date.now(), role: 'user', content: text })
    sending.value = true
    error.value = null

    const placeholder = { _id: Date.now() + 1, role: 'assistant', content: '', loading: true }
    messages.value.push(placeholder)

    try {
      const res = await fetch(`${BASE}/kb/${kbId}/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: text, conversation_id: conversationId.value }),
      })

      if (!res.ok) {
        const body = await res.json().catch(() => ({}))
        throw new Error(body.detail || res.statusText)
      }

      const data = await res.json()
      conversationId.value = data.conversation_id

      const idx = messages.value.indexOf(placeholder)
      messages.value[idx] = {
        _id: data.message_id,
        role: 'assistant',
        content: data.answer,
        sources: data.sources || [],
        model_used: data.model_used,
        tier_used: data.tier_used,
        latency_ms: data.latency_ms,
        loading: false,
      }
    } catch (e) {
      const idx = messages.value.indexOf(placeholder)
      messages.value[idx] = {
        _id: Date.now(),
        role: 'assistant',
        content: '',
        error: e.message,
        loading: false,
      }
      error.value = e.message
    } finally {
      sending.value = false
    }
  }

  async function clearConversation(kbId) {
    if (conversationId.value) {
      await fetch(`${BASE}/kb/${kbId}/chat/${conversationId.value}`, { method: 'DELETE' })
    }
    reset()
  }

  return { messages, conversationId, sending, error, send, clearConversation, reset }
}
