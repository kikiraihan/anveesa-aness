<script setup>
import { ref } from 'vue'
import KbSidebar from './components/KbSidebar.vue'
import ChatWindow from './components/ChatWindow.vue'

const selectedKb = ref(null)

function onSelect(kb) {
  selectedKb.value = kb
}
</script>

<template>
  <div class="flex h-screen overflow-hidden">
    <KbSidebar :selected-id="selectedKb?.id" @select="onSelect" />

    <main class="flex-1 overflow-hidden">
      <!-- Chat -->
      <ChatWindow v-if="selectedKb" :kb="selectedKb" />

      <!-- Empty state -->
      <div v-else class="h-full flex flex-col items-center justify-center bg-gray-50 text-center px-6">
        <div class="w-16 h-16 rounded-2xl bg-indigo-50 flex items-center justify-center mb-5">
          <svg class="w-8 h-8 text-indigo-400" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5"
              d="M12 6.253v13m0-13C10.832 5.477 9.246 5 7.5 5S4.168 5.477 3 6.253v13C4.168 18.477 5.754 18 7.5 18s3.332.477 4.5 1.253m0-13C13.168 5.477 14.754 5 16.5 5c1.747 0 3.332.477 4.5 1.253v13C19.832 18.477 18.247 18 16.5 18c-1.746 0-3.332.477-4.5 1.253" />
          </svg>
        </div>
        <h2 class="text-lg font-semibold text-slate-700">Select a Knowledge Base</h2>
        <p class="text-slate-400 text-sm mt-2 max-w-xs">
          Choose a knowledge base from the sidebar, or create a new one to get started.
        </p>
      </div>
    </main>
  </div>
</template>
