<script setup>
import { ref, onMounted } from 'vue'
import FileUpload from './FileUpload.vue'
import { useKb } from '../composables/useKb.js'

const emit = defineEmits(['select'])
const props = defineProps({
  selectedId: { type: String, default: null },
})

const { kbs, loading, fetchKbs, createKb, deleteKb } = useKb()

const showNewForm = ref(false)
const newName = ref('')
const newDesc = ref('')
const creating = ref(false)
const createError = ref(null)
const deletingId = ref(null)

onMounted(fetchKbs)

async function submitCreate() {
  if (!newName.value.trim()) return
  creating.value = true
  createError.value = null
  try {
    const kb = await createKb(newName.value.trim(), newDesc.value.trim())
    newName.value = ''
    newDesc.value = ''
    showNewForm.value = false
    emit('select', kb)
  } catch (e) {
    createError.value = e.message
  } finally {
    creating.value = false
  }
}

async function handleDelete(kb, e) {
  e.stopPropagation()
  if (!confirm(`Delete "${kb.name}"? This will remove all its chunks and conversations.`)) return
  deletingId.value = kb.id
  try {
    await deleteKb(kb.id)
    if (props.selectedId === kb.id) emit('select', null)
  } finally {
    deletingId.value = null
  }
}
</script>

<template>
  <aside class="w-72 shrink-0 flex flex-col bg-slate-900 border-r border-slate-800 h-full overflow-hidden">
    <!-- Brand -->
    <div class="px-5 py-5 border-b border-slate-800">
      <div class="flex items-center gap-2.5">
        <div class="w-7 h-7 rounded-lg bg-indigo-600 flex items-center justify-center shrink-0">
          <svg class="w-4 h-4 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2"
              d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z" />
          </svg>
        </div>
        <span class="font-semibold text-white text-sm tracking-tight">Anveesa Aness</span>
      </div>
    </div>

    <!-- KB list -->
    <div class="flex-1 overflow-y-auto py-3">
      <p class="px-5 text-[11px] font-semibold text-slate-500 uppercase tracking-wider mb-2">
        Knowledge Bases
      </p>

      <div v-if="loading" class="px-5 py-2 text-xs text-slate-500">Loading...</div>
      <div v-else-if="!kbs.length" class="px-5 py-2 text-xs text-slate-500">No knowledge bases yet.</div>

      <div v-for="kb in kbs" :key="kb.id">
        <!-- KB row -->
        <button
          @click="emit('select', kb)"
          :class="[
            'w-full flex items-center justify-between px-5 py-2.5 text-left transition-colors group',
            selectedId === kb.id
              ? 'bg-indigo-600 text-white'
              : 'text-slate-300 hover:bg-slate-800 hover:text-white',
          ]"
        >
          <span class="text-sm truncate">{{ kb.name }}</span>
          <button
            @click="handleDelete(kb, $event)"
            :disabled="deletingId === kb.id"
            :class="[
              'shrink-0 p-1 rounded opacity-0 group-hover:opacity-100 transition-opacity',
              selectedId === kb.id ? 'hover:bg-indigo-500' : 'hover:bg-slate-700',
            ]"
            title="Delete"
          >
            <svg class="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </button>

        <!-- File upload — only for selected KB -->
        <div v-if="selectedId === kb.id" class="bg-slate-800/50 border-t border-b border-slate-700/50">
          <p class="px-5 pt-3 pb-1 text-[11px] font-semibold text-slate-500 uppercase tracking-wider">Upload Files</p>
          <FileUpload :kb-id="kb.id" />
        </div>
      </div>
    </div>

    <!-- New KB form -->
    <div class="border-t border-slate-800 p-3">
      <div v-if="showNewForm" class="space-y-2">
        <input
          v-model="newName"
          @keydown.enter="submitCreate"
          @keydown.esc="showNewForm = false"
          placeholder="KB name"
          class="w-full bg-slate-800 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white placeholder-slate-500 focus:outline-none focus:ring-1 focus:ring-indigo-500"
          autofocus
        />
        <input
          v-model="newDesc"
          @keydown.enter="submitCreate"
          @keydown.esc="showNewForm = false"
          placeholder="Description (optional)"
          class="w-full bg-slate-800 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white placeholder-slate-500 focus:outline-none focus:ring-1 focus:ring-indigo-500"
        />
        <p v-if="createError" class="text-xs text-red-400">{{ createError }}</p>
        <div class="flex gap-2">
          <button
            @click="submitCreate"
            :disabled="creating || !newName.trim()"
            class="flex-1 bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white text-sm rounded-lg py-2 transition-colors"
          >
            {{ creating ? 'Creating...' : 'Create' }}
          </button>
          <button
            @click="showNewForm = false"
            class="flex-1 bg-slate-800 hover:bg-slate-700 text-slate-300 text-sm rounded-lg py-2 transition-colors"
          >
            Cancel
          </button>
        </div>
      </div>

      <button
        v-else
        @click="showNewForm = true"
        class="w-full flex items-center gap-2 px-3 py-2.5 text-sm text-slate-400 hover:text-white hover:bg-slate-800 rounded-lg transition-colors"
      >
        <svg class="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 4v16m8-8H4" />
        </svg>
        New Knowledge Base
      </button>
    </div>
  </aside>
</template>
