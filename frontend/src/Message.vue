<script setup>
import { computed } from 'vue'

const props = defineProps({
  turn: { type: Object, required: true },
})

const time = computed(() =>
  props.turn.at
    ? props.turn.at.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
    : ''
)
</script>

<template>
  <div class="row" :class="[turn.who, turn.state]">
    <div v-if="turn.who === 'bot'" class="avatar" aria-hidden="true">L</div>

    <div class="stack">
      <div class="bubble">
        <!-- While waiting, the bubble holds the typing indicator instead of
             text, which is what a support widget does. -->
        <span v-if="turn.state === 'pending'" class="typing" aria-label="Typing">
          <i></i><i></i><i></i>
        </span>

        <template v-else>
          {{ turn.text }}

          <!-- `sources` is only an array once the API has answered. An empty one
               is the guardrail's refusal signal, so it stays visually distinct
               from an answer that carries citations. -->
          <div v-if="Array.isArray(turn.sources)" class="sources">
            <span v-if="turn.sources.length" class="label">source:</span>
            <span v-if="!turn.sources.length" class="cite none">
              not covered by the knowledge base
            </span>
            <span v-for="source in turn.sources" :key="source" class="cite">
              {{ source }}
            </span>
          </div>
        </template>
      </div>

      <time v-if="time && turn.state !== 'pending'" class="ts">{{ time }}</time>
    </div>
  </div>
</template>

<style scoped>
.row {
  display: flex;
  align-items: flex-end;
  gap: 8px;
}

.row.you {
  justify-content: flex-end;
}

.avatar {
  flex: none;
  width: 28px;
  height: 28px;
  border-radius: 50%;
  background: var(--accent);
  color: #fff;
  font-size: 12px;
  font-weight: 600;
  display: grid;
  place-items: center;
  margin-bottom: 18px;
}

.stack {
  display: flex;
  flex-direction: column;
  max-width: 78%;
}

.bubble {
  padding: 10px 13px;
  border-radius: 16px;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.you .bubble {
  background: var(--you-bg);
  color: var(--you-ink);
  border-bottom-right-radius: 5px;
}

.bot .bubble {
  background: var(--panel);
  border: 1px solid var(--line);
  border-bottom-left-radius: 5px;
}

.bot.refused .bubble {
  background: var(--refuse-bg);
  border-color: var(--refuse-line);
}

.bot.error .bubble {
  color: var(--error-ink);
}

.ts {
  font-size: 11px;
  color: var(--muted);
  margin: 4px 4px 0;
}

.you .ts {
  text-align: right;
}

.sources {
  margin-top: 9px;
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  align-items: center;
}

.sources .label {
  color: var(--muted);
  font-size: 12px;
}

.cite {
  font: 12px/1 ui-monospace, SFMono-Regular, Consolas, monospace;
  background: var(--bg);
  border: 1px solid var(--line);
  color: var(--muted);
  padding: 4px 7px;
  border-radius: 999px;
}

.cite.none {
  font-style: italic;
  font-family: inherit;
}

.typing {
  display: flex;
  gap: 4px;
  padding: 3px 2px;
}

.typing i {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--muted);
  animation: bounce 1.3s infinite ease-in-out;
}

.typing i:nth-child(2) {
  animation-delay: 0.15s;
}

.typing i:nth-child(3) {
  animation-delay: 0.3s;
}

@keyframes bounce {
  0%,
  60%,
  100% {
    transform: translateY(0);
    opacity: 0.45;
  }
  30% {
    transform: translateY(-4px);
    opacity: 1;
  }
}

@media (prefers-reduced-motion: reduce) {
  .typing i {
    animation: none;
  }
}
</style>
