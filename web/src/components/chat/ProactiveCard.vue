<script setup lang="ts">
import { computed, ref } from "vue";
import type { ConversationFile, GeneratedImageItem, ProactiveCardMeta } from "../../types";
import { api } from "../../api/client";
import { categoryLabel, resolveProactiveTheme } from "../../lib/proactive";
import { useRealtimeStore } from "../../stores/realtime";
import MarkdownRenderer from "./MarkdownRenderer.vue";
import GeneratedImageBlock from "./GeneratedImageBlock.vue";

const props = defineProps<{
  card: ProactiveCardMeta;
  content: string;
  generatedImages?: GeneratedImageItem[];
}>();

const emit = defineEmits<{
  preview: [file: ConversationFile];
  download: [file: ConversationFile];
  reply: [];
}>();

const realtime = useRealtimeStore();
const optingOut = ref(false);
const optedOutDone = ref(false);
const optOutError = ref<string | null>(null);

const theme = computed(() => resolveProactiveTheme(props.card.theme));
const badgeText = computed(() => props.card.badge_text || categoryLabel(props.card.category));
const emoji = computed(() => props.card.emoji || "✨");

async function onOptOut() {
  if (!props.card.event_id || optingOut.value || optedOutDone.value) return;
  optingOut.value = true;
  optOutError.value = null;
  try {
    await api.post(`/proactive/events/${props.card.event_id}/opt-out`);
    optedOutDone.value = true;
    void realtime.refreshProactiveUnread();
  } catch (e: any) {
    optOutError.value = e?.detail?.detail ?? e?.message ?? "操作失败，请稍后重试";
  } finally {
    optingOut.value = false;
  }
}
</script>

<template>
  <div
    class="w-full max-w-[540px] rounded-[24px] border p-4 shadow-xs transition-shadow hover:shadow-sm sm:p-5 motion-reduce:transition-none"
    :class="theme.cardClass"
  >
    <div class="mb-2.5 flex flex-wrap items-center gap-2">
      <span
        class="inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11.5px] font-semibold"
        :class="theme.badgeClass"
      >
        <span aria-hidden="true">{{ emoji }}</span>
        <span>{{ badgeText }}</span>
      </span>
      <span
        v-if="card.avatar_blended"
        class="inline-flex items-center rounded-full bg-canvas/75 px-2 py-0.5 text-[11px] font-medium text-fg-muted ring-1 ring-line/60 dark:bg-surface/70"
      >
        头像融合定制
      </span>
      <span
        v-if="card.is_test"
        class="inline-flex items-center rounded-full bg-canvas/75 px-2 py-0.5 text-[11px] font-medium text-fg-faint ring-1 ring-line/60"
      >
        测试预览
      </span>
    </div>

    <h3 v-if="card.title" class="mb-1.5 text-[16px] font-semibold tracking-tight text-fg">
      {{ card.title }}
    </h3>

    <div data-message-content class="text-[14.5px] leading-relaxed text-fg/95">
      <MarkdownRenderer :content="content" />
    </div>

    <div v-if="generatedImages?.length" class="mt-3.5 flex flex-col gap-3">
      <GeneratedImageBlock
        v-for="img in generatedImages"
        :key="img.call_id || img.file_id"
        :item="img"
        @preview="emit('preview', $event)"
        @download="emit('download', $event)"
      />
    </div>

    <div class="mt-3.5 flex flex-wrap items-center justify-between gap-2 border-t border-line/50 pt-2.5 text-[12px]">
      <button
        type="button"
        class="focus-ring rounded-full bg-canvas/85 px-3 py-1 font-medium text-fg transition-colors hover:bg-canvas dark:bg-surface/80 dark:hover:bg-surface"
        @click="emit('reply')"
      >
        回句悄悄话
      </button>

      <div class="flex items-center gap-2">
        <span v-if="optOutError" class="text-[11.5px] text-danger">{{ optOutError }}</span>
        <span v-else-if="optedOutDone" class="text-[11.5px] text-fg-muted">
          已为你关闭「{{ categoryLabel(card.category) }}」推送
        </span>
        <button
          v-else-if="card.event_id && !card.is_test"
          type="button"
          class="focus-ring rounded-full px-2 py-1 text-[11.5px] text-fg-faint transition-colors hover:bg-hover/70 hover:text-fg-muted disabled:opacity-50"
          :disabled="optingOut"
          @click="onOptOut"
        >
          {{ optingOut ? "关闭中…" : "不再接收此类祝福" }}
        </button>
      </div>
    </div>
  </div>
</template>
