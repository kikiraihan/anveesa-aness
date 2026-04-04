<script setup>
import SourceCitation from './SourceCitation.vue'

defineProps({
  message: {
    type: Object,
    required: true,
  },
})

const tierLabel = (t) => ['', 'T1', 'T2', 'T3'][t] ?? ''
</script>

<template>
  <!-- User message -->
  <div v-if="message.role === 'user'" class="flex justify-end">
    <div class="max-w-[75%] px-4 py-2.5 bg-indigo-600 text-white rounded-2xl rounded-tr-sm text-sm leading-relaxed">
      {{ message.content }}
    </div>
  </div>

  <!-- Assistant message -->
  <div v-else class="flex justify-start">
    <div class="max-w-[80%]">
      <!-- Loading indicator -->
      <div v-if="message.loading" class="px-4 py-3 bg-white border border-slate-200 rounded-2xl rounded-tl-sm">
        <div class="flex gap-1.5 items-center">
          <span class="w-2 h-2 rounded-full bg-slate-400 animate-bounce [animation-delay:0ms]"></span>
          <span class="w-2 h-2 rounded-full bg-slate-400 animate-bounce [animation-delay:150ms]"></span>
          <span class="w-2 h-2 rounded-full bg-slate-400 animate-bounce [animation-delay:300ms]"></span>
        </div>
      </div>

      <!-- Error -->
      <div v-else-if="message.error" class="px-4 py-3 bg-red-50 border border-red-200 rounded-2xl rounded-tl-sm text-sm text-red-600">
        {{ message.error }}
      </div>

      <!-- Normal response -->
      <div v-else class="px-4 py-3 bg-white border border-slate-200 rounded-2xl rounded-tl-sm">
        <p class="text-sm text-slate-800 leading-relaxed whitespace-pre-wrap">{{ message.content }}</p>
        <SourceCitation :sources="message.sources || []" />
        <div v-if="message.model_used" class="mt-2 flex items-center gap-2">
          <span class="text-[11px] text-slate-400">
            {{ message.model_used }} &middot; {{ tierLabel(message.tier_used) }} &middot; {{ message.latency_ms }}ms
          </span>
        </div>
      </div>
    </div>
  </div>
</template>
