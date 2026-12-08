<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onBeforeUpdate, onMounted, ref, watch } from "vue";
import type { CitationItem, ConversationFile, DeliverableTarget, Message, MessageQuote } from "../../types";
import { useChatStore } from "../../stores/chat";
import { useSmartStreamScroll } from "../../composables/useSmartStreamScroll";
import { useChatTimeNow } from "../../composables/useChatTimeNow";
import { formatChatDividerTime, shouldShowChatTimeDivider } from "../../lib/chatTime";
import ChatTimeDivider from "./ChatTimeDivider.vue";
import MessageBubble from "./MessageBubble.vue";

const props = defineProps<{
  messages: Message[];
  focusMessageId?: string | null;
  downloadingFileId?: string | null;
  bottomInset?: number;
  isMainConversation?: boolean;
}>();
const emit = defineEmits<{
  steps: [id: string];
  "focus-handled": [];
  regenerate: [assistantMessageId: string];
  edit: [userMessageId: string, content: string];
  quote: [quote: MessageQuote];
  fork: [messageId: string];
  "preview-html": [html: string];
  "preview-file": [file: ConversationFile];
  "open-deliverable": [target: DeliverableTarget];
  "open-lightbox": [file: ConversationFile, siblings: ConversationFile[]];
  "download-file": [file: ConversationFile];
  "open-citation": [citation: CitationItem];
}>();

const TOP_CLEARANCE = 88;
const DEFAULT_BOTTOM_GAP = 148;

const chat = useChatStore();
const container = ref<HTMLElement | null>(null);
const wrapper = ref<HTMLElement | null>(null);
const itemRefs = ref<(HTMLElement | null)[]>([]);
const baseBottomGap = computed(() => Math.max(DEFAULT_BOTTOM_GAP, (props.bottomInset ?? 0) + 20));
const extraTurnSpacer = ref(0);
const highlightedId = ref<string | null>(null);
const selectionQuote = ref<{ quote: MessageQuote; top: number; left: number } | null>(null);

function onListMouseUp() {
  const sel = window.getSelection();
  if (!sel || sel.isCollapsed || !container.value) {
    selectionQuote.value = null;
    return;
  }
  const text = sel.toString().trim();
  if (!text || text.length < 2) {
    selectionQuote.value = null;
    return;
  }
  const anchorEl =
    sel.anchorNode instanceof Element ? sel.anchorNode : sel.anchorNode?.parentElement ?? null;
  const contentBox = anchorEl?.closest("[data-message-content]");
  const msgEl = anchorEl?.closest("[data-message-id]") as HTMLElement | null;
  if (!contentBox || !msgEl) {
    selectionQuote.value = null;
    return;
  }
  const msgId = msgEl.dataset.messageId;
  const msgRole = msgEl.dataset.messageRole === "user" ? "user" : "assistant";
  if (!msgId) {
    selectionQuote.value = null;
    return;
  }
  const range = sel.getRangeAt(0);
  const rect = range.getBoundingClientRect();
  const cRect = container.value.getBoundingClientRect();
  selectionQuote.value = {
    quote: {
      message_id: msgId,
      role: msgRole,
      text: text.slice(0, 2000),
    },
    top: Math.max(12, rect.top - cRect.top + container.value.scrollTop - 38),
    left: Math.min(Math.max(16, rect.left - cRect.left + rect.width / 2 - 48), Math.max(16, cRect.width - 120)),
  };
}

function applySelectionQuote() {
  if (!selectionQuote.value) return;
  emit("quote", selectionQuote.value.quote);
  selectionQuote.value = null;
  window.getSelection()?.removeAllRanges();
}

let turnRevealActive = false;
let turnRevealInitialized = false;
let resizeObserver: ResizeObserver | null = null;
let highlightTimer: number | null = null;

const smartScroll = useSmartStreamScroll(container);
const nowMs = useChatTimeNow();

const visibleMessages = computed(() => props.messages.filter((m) => m.role !== "tool"));

const dividerLabels = computed(() => {
  const msgs = visibleMessages.value;
  const now = nowMs.value;
  return msgs.map((m, idx) => {
    const prev = idx > 0 ? msgs[idx - 1] : null;
    if (!shouldShowChatTimeDivider(prev?.created_at, m.created_at)) return null;
    return formatChatDividerTime(m.created_at, now) || null;
  });
});

const latestTurnStartIndex = computed(() => {
  const msgs = visibleMessages.value;
  for (let i = msgs.length - 1; i >= 0; i--) {
    if (msgs[i].role === "user") return i;
  }
  return msgs.length > 0 ? msgs.length - 1 : -1;
});

onBeforeUpdate(() => {
  itemRefs.value = [];
});

function setItemRef(index: number, el: HTMLElement | null) {
  itemRefs.value[index] = el;
}

function measureTurnSpacer(): { el: HTMLElement; targetTop: number } | null {
  const el = container.value;
  const idx = latestTurnStartIndex.value;
  const startEl = idx >= 0 ? itemRefs.value[idx] : null;
  const lastEl = itemRefs.value[visibleMessages.value.length - 1];
  if (!el || !startEl || !lastEl) {
    extraTurnSpacer.value = 0;
    turnRevealActive = false;
    return null;
  }
  const targetTop = startEl.offsetTop;
  if (!turnRevealActive) {
    return { el, targetTop };
  }
  const contentBottom = lastEl.offsetTop + lastEl.offsetHeight;
  const latestTurnHeight = Math.max(0, contentBottom - targetTop);
  const usableHeight = Math.max(0, el.clientHeight - TOP_CLEARANCE - baseBottomGap.value);
  const needed = Math.max(0, usableHeight - latestTurnHeight);
  const nextExtra = turnRevealInitialized ? Math.min(extraTurnSpacer.value, needed) : needed;
  turnRevealInitialized = true;
  if (Math.abs(extraTurnSpacer.value - nextExtra) > 0.5) {
    extraTurnSpacer.value = nextExtra;
  }
  if (nextExtra <= 0.5) {
    extraTurnSpacer.value = 0;
    turnRevealActive = false;
  }
  return { el, targetTop };
}

async function scrollToLatestTurnTop() {
  turnRevealActive = latestTurnStartIndex.value > 0;
  turnRevealInitialized = false;
  smartScroll.autoFollow.value = true;
  await nextTick();
  const measured = measureTurnSpacer();
  await nextTick();
  if (!measured) return;
  if (turnRevealActive) {
    smartScroll.scrollToTopPosition(Math.max(0, measured.targetTop - TOP_CLEARANCE));
  } else {
    smartScroll.jumpToBottom("smooth");
  }
}

const LOAD_OLDER_THRESHOLD_PX = 240;

/** Load the next older page and keep the viewport anchored on what the user was reading. */
async function loadOlderPreservingScroll() {
  const el = container.value;
  if (!el || !chat.hasMoreOlder || chat.loadingOlder) return;
  const prevHeight = el.scrollHeight;
  const prevTop = el.scrollTop;
  const added = await chat.loadOlder();
  if (!added) return;
  await nextTick();
  const cur = container.value;
  if (cur) cur.scrollTop = prevTop + (cur.scrollHeight - prevHeight);
  await nextTick();
  void fillIfNotScrollable();
}

/** Short viewport (not scrollable yet) but older messages exist: keep loading. */
async function fillIfNotScrollable() {
  const el = container.value;
  if (!el || !chat.hasMoreOlder || chat.loadingOlder) return;
  if (el.scrollHeight <= el.clientHeight + LOAD_OLDER_THRESHOLD_PX) {
    await loadOlderPreservingScroll();
  }
}

function onContainerScroll() {
  const el = container.value;
  if (!el) return;
  if (el.scrollTop < LOAD_OLDER_THRESHOLD_PX) void loadOlderPreservingScroll();
}

async function scrollToMessage(id: string) {
  smartScroll.disengage();
  turnRevealActive = false;
  if (!props.messages.some((m) => m.id === id) && chat.hasMoreOlder) {
    await chat.ensureMessageLoaded(id);
  }
  await nextTick();
  const el = container.value;
  const idx = visibleMessages.value.findIndex((m) => m.id === id);
  const targetEl = idx >= 0 ? itemRefs.value[idx] : null;
  if (!el || !targetEl) {
    smartScroll.jumpToBottom("instant");
    return;
  }
  const usableHeight = Math.max(0, el.clientHeight - TOP_CLEARANCE - baseBottomGap.value);
  const lastEl = itemRefs.value[visibleMessages.value.length - 1];
  const contentFromTarget = lastEl ? Math.max(0, lastEl.offsetTop + lastEl.offsetHeight - targetEl.offsetTop) : 0;
  const neededExtra = Math.max(0, usableHeight - contentFromTarget);
  if (neededExtra > extraTurnSpacer.value) {
    extraTurnSpacer.value = neededExtra;
    await nextTick();
  }
  smartScroll.scrollToTopPosition(Math.max(0, targetEl.offsetTop - TOP_CLEARANCE));
  highlightedId.value = id;
  if (highlightTimer) window.clearTimeout(highlightTimer);
  highlightTimer = window.setTimeout(() => {
    highlightedId.value = null;
    highlightTimer = null;
  }, 1800);
  emit("focus-handled");
}

// Switch conversation -> reset turn spacer and land cleanly at bottom
watch(
  () => chat.convId,
  async () => {
    turnRevealActive = false;
    turnRevealInitialized = false;
    extraTurnSpacer.value = 0;
    await nextTick();
    if (!props.focusMessageId) {
      smartScroll.jumpToBottom("instant");
    }
  },
);

// Explicit new turn (send / regenerate / edit-resend) -> Top-anchored turn reveal
watch(
  () => chat.latestTurnTriggerSeq,
  async (seq) => {
    if (seq > 0) {
      await scrollToLatestTurnTop();
    }
  },
);

// Streaming growth -> monotonically shrink spacer, then smoothly follow bottom if user didn't scroll away
const streamSignature = computed(() => {
  const last = visibleMessages.value[visibleMessages.value.length - 1];
  return `${visibleMessages.value.length}:${last?.content.length ?? 0}:${last?.status ?? ""}`;
});

watch(
  streamSignature,
  async () => {
    await nextTick();
    measureTurnSpacer();
    await nextTick();
    if (smartScroll.autoFollow.value) {
      smartScroll.followBottomSmooth();
    } else {
      smartScroll.syncVisibility();
    }
  },
  { flush: "post" },
);

// Bottom overlay height change (ApprovalCard / ClarifyCard / multi-line composer) -> keep bottom clear
watch(
  baseBottomGap,
  async () => {
    await nextTick();
    if (smartScroll.autoFollow.value) {
      smartScroll.followBottomSmooth();
    } else {
      smartScroll.syncVisibility();
    }
  },
  { flush: "post" },
);

watch(
  () => props.focusMessageId,
  (id) => {
    if (id) void scrollToMessage(id);
  },
);

onMounted(async () => {
  if (props.focusMessageId) {
    await scrollToMessage(props.focusMessageId);
  } else {
    await nextTick();
    smartScroll.jumpToBottom("instant");
  }
  void fillIfNotScrollable();
  if (typeof ResizeObserver !== "undefined") {
    resizeObserver = new ResizeObserver(() => {
      measureTurnSpacer();
      if (smartScroll.autoFollow.value && !smartScroll.isUserInteracting.value) {
        smartScroll.followBottomSmooth();
      } else {
        smartScroll.syncVisibility();
      }
    });
    if (container.value) resizeObserver.observe(container.value);
    if (wrapper.value) resizeObserver.observe(wrapper.value);
  }
});

onBeforeUnmount(() => {
  resizeObserver?.disconnect();
  resizeObserver = null;
  if (highlightTimer) window.clearTimeout(highlightTimer);
});

defineExpose({
  showJumpToBottom: smartScroll.showJumpToBottom,
  jumpToBottom: () => smartScroll.jumpToBottom("smooth"),
  scrollContainer: container,
});
</script>

<template>
  <div
    ref="container"
    v-scrollbar
    tabindex="-1"
    class="custom-scrollbar relative h-full overflow-y-auto outline-none"
    @mouseup="onListMouseUp"
    @scroll.passive="onContainerScroll"
  >
    <!-- Floating text-selection quote button -->
    <button
      v-if="selectionQuote"
      type="button"
      class="absolute z-30 inline-flex items-center gap-1 rounded-full bg-primary px-3 py-1 text-xs font-medium text-primary-fg shadow-md transition-transform hover:scale-105"
      :style="{ top: `${selectionQuote.top}px`, left: `${selectionQuote.left}px` }"
      @mousedown.prevent="applySelectionQuote"
    >
      <span>+ 引用回复</span>
    </button>
    <div ref="wrapper" class="relative mx-auto flex w-full max-w-4xl flex-col gap-5 px-4 pt-[88px] sm:px-6">
      <div v-if="chat.hasMoreOlder" class="flex justify-center">
        <button
          type="button"
          class="focus-ring inline-flex items-center gap-2 rounded-full bg-surface/85 px-3 py-1 text-xs text-fg-faint transition-colors hover:bg-hover hover:text-fg"
          :disabled="chat.loadingOlder"
          @click="loadOlderPreservingScroll"
        >
          <span v-if="chat.loadingOlder" class="h-3 w-3 animate-spin rounded-full border-2 border-fg-faint/40 border-t-fg-faint" />
          {{ chat.loadingOlder ? "正在加载更早的消息…" : "上滑或点击加载更早的消息" }}
        </button>
      </div>
      <div
        v-for="(m, idx) in visibleMessages"
        :key="chat.stableKeyOf(m.id)"
        class="flex flex-col"
        :class="idx < visibleMessages.length - 6 ? 'message-deferred' : ''"
      >
        <ChatTimeDivider
          v-if="dividerLabels[idx]"
          :datetime="m.created_at"
          :label="dividerLabels[idx]!"
          class="mb-4 mt-1"
        />
        <div
          :ref="(el) => setItemRef(idx, el as HTMLElement | null)"
          class="-mx-2 rounded-2xl px-2 py-1 transition-colors duration-700"
          :class="highlightedId === m.id ? 'bg-accent-weak/75' : ''"
        >
          <MessageBubble
            :message="m"
            :downloading-file-id="downloadingFileId"
            :is-main-conversation="isMainConversation"
            @steps="emit('steps', m.id)"
            @regenerate="emit('regenerate', $event)"
            @edit="(id, content) => emit('edit', id, content)"
            @quote="emit('quote', $event)"
            @fork="emit('fork', $event)"
            @jump-to-message="scrollToMessage($event)"
            @preview-html="emit('preview-html', $event)"
            @preview-file="emit('preview-file', $event)"
            @open-deliverable="emit('open-deliverable', $event)"
            @open-lightbox="(f, list) => emit('open-lightbox', f, list)"
            @download-file="emit('download-file', $event)"
            @open-citation="emit('open-citation', $event)"
          />
        </div>
      </div>
      <div
        aria-hidden="true"
        class="shrink-0"
        :style="{ height: `${Math.round(baseBottomGap + extraTurnSpacer)}px` }"
      />
    </div>
  </div>
</template>
