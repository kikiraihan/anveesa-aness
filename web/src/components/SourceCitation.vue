<script setup>
defineProps({
  sources: {
    type: Array,
    default: () => [],
  },
})
</script>

<template>
  <div v-if="sources.length" class="mt-3 space-y-1">
    <p class="text-xs font-medium text-slate-400 uppercase tracking-wide">Sources</p>
    <div class="flex flex-wrap gap-2">
      <div
        v-for="src in sources"
        :key="src.chunk_id"
        class="flex items-center gap-1.5 px-2 py-1 bg-slate-100 rounded-md text-xs text-slate-600 border border-slate-200"
        :title="src.section_path || src.source_file"
      >
        <svg class="w-3 h-3 text-slate-400 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2"
            d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
        </svg>
        <span class="truncate max-w-[200px]">
          {{ src.section_path || src.source_file }}
        </span>
        <span class="text-slate-400 shrink-0">{{ (src.similarity * 100).toFixed(0) }}%</span>
      </div>
    </div>
  </div>
</template>
