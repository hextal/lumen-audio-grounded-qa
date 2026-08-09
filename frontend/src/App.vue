<script setup>
import { computed, nextTick, onMounted, ref } from 'vue'

import Message from './Message.vue'

// Openers that map onto the six articles in data/, so the suggestions can
// always be answered from the KB rather than tripping the refusal guardrail.
const QUICK_REPLIES = [
  'How long is the return window?',
  'What does the warranty cover?',
  'Where do you ship?',
  'My item arrived faulty',
]

const turns = ref([
  {
    who: 'bot',
    at: new Date(),
    text: 'Hi! I can help with returns, warranty, shipping, faulty items and changes to an order. What do you need?',
  },
])
const question = ref('')
const sending = ref(false)
const log = ref(null)
const input = ref(null)

// The openers are a first-contact affordance: once the conversation has begun
// they stop being useful and just take up room.
const showQuickReplies = computed(() => !turns.value.some((t) => t.who === 'you'))

async function scrollToBottom() {
  await nextTick()
  if (log.value) log.value.scrollTop = log.value.scrollHeight
}

async function push(turn) {
  turns.value.push(turn)
  await scrollToBottom()
}

async function send(text) {
  if (!text || sending.value) return

  question.value = ''
  sending.value = true
  await push({ who: 'you', text, at: new Date() })
  await push({ who: 'bot', state: 'pending' })
  const pending = turns.value.length - 1

  try {
    const res = await fetch('/ask', {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ question: text }),
    })
    const data = await res.json().catch(() => ({}))

    if (!res.ok) {
      turns.value[pending] = {
        who: 'bot',
        state: 'error',
        at: new Date(),
        text: data.error || `Request failed (${res.status}).`,
      }
    } else {
      const sources = data.sources || []
      turns.value[pending] = {
        who: 'bot',
        at: new Date(),
        text: data.answer,
        sources,
        state: sources.length ? undefined : 'refused',
      }
    }
  } catch {
    turns.value[pending] = {
      who: 'bot',
      state: 'error',
      at: new Date(),
      text: "Couldn't reach the server. Is it still running?",
    }
  } finally {
    sending.value = false
    await scrollToBottom()
    input.value?.focus()
  }
}

onMounted(() => input.value?.focus())
</script>

<template>
  <main>
    <header>
      <div class="agent" aria-hidden="true">L</div>
      <div class="who">
        <strong>Lumen Support</strong>
        <span class="status"><i></i>Online — replies instantly</span>
      </div>
    </header>

    <div ref="log" class="log" aria-live="polite">
      <Message v-for="(turn, i) in turns" :key="i" :turn="turn" />

      <div v-if="showQuickReplies" class="quick">
        <button
          v-for="reply in QUICK_REPLIES"
          :key="reply"
          type="button"
          :disabled="sending"
          @click="send(reply)"
        >
          {{ reply }}
        </button>
      </div>
    </div>

    <form autocomplete="off" @submit.prevent="send(question.trim())">
      <input
        ref="input"
        v-model="question"
        placeholder="Message Lumen Support…"
        aria-label="Your message"
        required
      />
      <button class="send" type="submit" :disabled="sending" aria-label="Send message">
        <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
          <path d="M3 20.5 21 12 3 3.5 3 10l12 2-12 2z" fill="currentColor" />
        </svg>
      </button>
    </form>

    <p class="disclaimer">
      Answers come only from Lumen Audio's policy documentation, with the source
      article cited. · <a href="/">API reference</a>
    </p>
  </main>
</template>

<style scoped>
main {
  width: 100%;
  max-width: 640px;
  display: flex;
  flex-direction: column;
  height: 100vh;
  background: var(--bg);
  box-shadow: 0 0 0 1px var(--line);
}

header {
  display: flex;
  align-items: center;
  gap: 11px;
  padding: 14px 18px;
  background: var(--panel);
  border-bottom: 1px solid var(--line);
}

.agent {
  width: 38px;
  height: 38px;
  border-radius: 50%;
  background: var(--accent);
  color: #fff;
  font-weight: 600;
  display: grid;
  place-items: center;
}

.who {
  display: flex;
  flex-direction: column;
  line-height: 1.3;
}

.who strong {
  font-size: 15px;
}

.status {
  font-size: 12px;
  color: var(--muted);
  display: flex;
  align-items: center;
  gap: 5px;
}

.status i {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--online);
}

.log {
  flex: 1;
  overflow-y: auto;
  padding: 18px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.quick {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
  margin-top: 4px;
  padding-left: 36px; /* aligns with the bot bubbles, past the avatar */
}

.quick button {
  font: inherit;
  font-size: 13px;
  background: transparent;
  color: var(--accent);
  border: 1px solid var(--accent);
  border-radius: 999px;
  padding: 7px 12px;
  cursor: pointer;
}

.quick button:hover:not(:disabled) {
  background: var(--accent);
  color: #fff;
}

.quick button:disabled {
  opacity: 0.5;
  cursor: default;
}

form {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 12px 18px 0;
  background: var(--panel);
  border-top: 1px solid var(--line);
}

input {
  font: inherit;
  flex: 1;
  background: var(--bg);
  color: var(--ink);
  border: 1px solid var(--line);
  border-radius: 999px;
  padding: 11px 16px;
}

input:focus {
  outline: 2px solid var(--accent);
  outline-offset: -1px;
}

.send {
  flex: none;
  width: 40px;
  height: 40px;
  display: grid;
  place-items: center;
  border: none;
  border-radius: 50%;
  background: var(--accent);
  color: #fff;
  cursor: pointer;
}

.send:disabled {
  opacity: 0.5;
  cursor: default;
}

.disclaimer {
  margin: 0;
  padding: 9px 18px 14px;
  background: var(--panel);
  color: var(--muted);
  font-size: 11px;
  text-align: center;
}

.disclaimer a {
  color: var(--muted);
}
</style>
