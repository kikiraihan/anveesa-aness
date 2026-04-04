<script setup>
import { ref, watch, nextTick } from 'vue'
import MessageBubble from './MessageBubble.vue'
import { useChat } from '../composables/useChat.js'

const props = defineProps({
  kb: { type: Object, required: true },
})

const { messages, sending, send, clearConversation, reset } = useChat()
const input = ref('')
const messagesEl = ref(null)

// Reset chat when KB changes
watch(() => props.kb.id, () => reset())

// Scroll to bottom on new messages
watch(messages, () => {
  nextTick(() => {
    if (messagesEl.value) {
      messagesEl.value.scrollTop = messagesEl.value.scrollHeight
    }
  })
}, { deep: true })

async function handleSend() {
  const text = input.value.trim()
  if (!text) return
  input.value = ''
  await send(props.kb.id, text)
}

function handleKeydown(e) {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault()
    handleSend()
  }
}

async function handleClear() {
  await clearConversation(props.kb.id)
}
</script>

<template>
  <div class="flex flex-col h-full">
    <!-- Header -->
    <div class="flex items-center justify-between px-6 py-4 border-b border-slate-200 bg-white shrink-0">
      <div>
        <h2 class="font-semibold text-slate-800">{{ kb.name }}</h2>
        <p v-if="kb.description" class="text-xs text-slate-400 mt-0.5">{{ kb.description }}</p>
      </div>
      <button
        v-if="messages.length"
        @click="handleClear"
        class="text-xs text-slate-400 hover:text-slate-600 px-3 py-1.5 rounded-lg hover:bg-slate-100 transition-colors"
      >
        Clear chat
      </button>
    </div>

    <!-- Messages -->
    <div ref="messagesEl" class="flex-1 overflow-y-auto px-6 py-6 space-y-4">
      <!-- Empty state -->
      <div v-if="!messages.length" class="flex flex-col items-center justify-center h-full text-center">
        <div class="w-12 h-12 rounded-full bg-indigo-50 flex items-center justify-center mb-4">
          <svg class="w-6 h-6 text-indigo-400" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5"
              d="M8 12h.01M12 12h.01M16 12h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z" />
          </svg>
        </div>
        <p class="text-slate-500 font-medium">Ask anything about <span class="text-indigo-600">{{ kb.name }}</span></p>
        <p class="text-slate-400 text-sm mt-1">Questions are routed to the right model tier automatically.</p>
      </div>

      <MessageBubble v-for="msg in messages" :key="msg._id" :message="msg" />
    </div>

    <!-- Input bar -->
    <div class="px-6 py-4 border-t border-slate-200 bg-white shrink-0">
      <div class="flex items-end gap-3">
        <textarea
          v-model="input"
          @keydown="handleKeydown"
          :disabled="sending"
          rows="1"
          placeholder="Ask a question..."
          class="flex-1 resize-none rounded-xl border border-slate-200 px-4 py-3 text-sm text-slate-800 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-transparent disabled:opacity-50 max-h-32 overflow-y-auto"
          style="field-sizing: content; min-height: 46px"
        ></textarea>
        <button
          @click="handleSend"
          :disabled="sending || !input.trim()"
          class="shrink-0 w-11 h-11 flex items-center justify-center bg-indigo-600 text-white rounded-xl hover:bg-indigo-700 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
        >
          <svg class="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 19l9 2-9-18-9 18 9-2zm0 0v-8" />
          </svg>
        </button>
      </div>
      <p class="text-[11px] text-slate-400 mt-2">Enter to send &middot; Shift+Enter for new line</p>
    </div>
  </div>
</template>
