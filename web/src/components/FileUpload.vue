<script setup>
import { ref } from 'vue'
import { useKb } from '../composables/useKb.js'

const props = defineProps({
  kbId: { type: String, required: true },
})

const { ingestFiles, pollJob } = useKb()

const dragging = ref(false)
const job = ref(null)         // current job
const uploading = ref(false)
const error = ref(null)
const fileInput = ref(null)

function onDragover(e) { e.preventDefault(); dragging.value = true }
function onDragleave() { dragging.value = false }
function onDrop(e) {
  e.preventDefault()
  dragging.value = false
  const files = [...e.dataTransfer.files].filter(f => f.name.endsWith('.md'))
  if (files.length) upload(files)
}
function onFileChange(e) {
  const files = [...e.target.files]
  if (files.length) upload(files)
  e.target.value = ''
}

async function upload(files) {
  uploading.value = true
  error.value = null
  job.value = null
  try {
    const j = await ingestFiles(props.kbId, files)
    job.value = j
    await poll(j.id)
  } catch (e) {
    error.value = e.message
  } finally {
    uploading.value = false
  }
}

async function poll(jobId) {
  while (true) {
    await sleep(2000)
    const j = await pollJob(props.kbId, jobId)
    job.value = j
    if (j.status === 'done' || j.status === 'failed') break
  }
}

function sleep(ms) { return new Promise(r => setTimeout(r, ms)) }

function progress() {
  if (!job.value || !job.value.total) return 0
  return Math.round((job.value.processed / job.value.total) * 100)
}
</script>

<template>
  <div class="px-3 py-3">
    <!-- Drop zone -->
    <div
      v-if="!uploading && (!job || job.status === 'done' || job.status === 'failed')"
      @dragover="onDragover"
      @dragleave="onDragleave"
      @drop="onDrop"
      @click="fileInput.click()"
      :class="[
        'border-2 border-dashed rounded-xl px-3 py-4 text-center cursor-pointer transition-colors',
        dragging ? 'border-indigo-400 bg-indigo-900/20' : 'border-slate-600 hover:border-slate-500',
      ]"
    >
      <input ref="fileInput" type="file" multiple accept=".md" class="hidden" @change="onFileChange" />
      <svg class="w-5 h-5 mx-auto text-slate-500 mb-1.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5"
          d="M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M15 13l-3-3m0 0l-3 3m3-3v12" />
      </svg>
      <p class="text-xs text-slate-400">Drop <span class="text-slate-300">.md files</span> or click</p>
    </div>

    <!-- Uploading / polling progress -->
    <div v-if="uploading || (job && job.status === 'running') || (job && job.status === 'pending')"
      class="space-y-2">
      <div class="flex items-center gap-2">
        <svg class="w-4 h-4 text-indigo-400 animate-spin shrink-0" fill="none" viewBox="0 0 24 24">
          <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4" />
          <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8H4z" />
        </svg>
        <span class="text-xs text-slate-400">
          {{ uploading ? 'Uploading...' : `Ingesting ${job.processed ?? 0}/${job.total ?? '?'} files` }}
        </span>
      </div>
      <div v-if="job && job.total" class="w-full bg-slate-700 rounded-full h-1">
        <div class="bg-indigo-500 h-1 rounded-full transition-all" :style="{ width: progress() + '%' }"></div>
      </div>
    </div>

    <!-- Done -->
    <div v-if="job && job.status === 'done'" class="flex items-center gap-2 text-xs text-emerald-400">
      <svg class="w-4 h-4 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor">
        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7" />
      </svg>
      {{ job.processed }} file{{ job.processed !== 1 ? 's' : '' }} ingested
    </div>

    <!-- Error -->
    <div v-if="error || (job && job.status === 'failed')" class="text-xs text-red-400 flex items-start gap-1.5">
      <svg class="w-4 h-4 shrink-0 mt-0.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
      </svg>
      {{ error || job?.error || 'Ingestion failed' }}
    </div>
  </div>
</template>
