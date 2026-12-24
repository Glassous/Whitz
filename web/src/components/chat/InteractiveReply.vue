<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { api } from "../../api/client";
import { chatTicketHeaders } from "../../api/chatTickets";
import { useRealtimeStore } from "../../stores/realtime";
import { splitReply, type UiCard, type Selection } from "../../lib/interactive";
import InteractiveCard from "./InteractiveCard.vue";
import type { Message } from "../../types";

const props = defineProps<{ message: Message; convId: string; userId: string; live: boolean }>();
defineSlots<{ default(props: { text: string; last: boolean }): unknown }>();
const realtime = useRealtimeStore();
const parts = computed(() => splitReply(props.message.content));
const path = `/conversations/${props.convId}/ui/${props.message.id}`;
const cards = ref<Record<number, UiCard>>({});
const busy = ref(false), loading = ref(false), error = ref("");
let seq = 0, timer: ReturnType<typeof setTimeout> | undefined;
const count = computed(() => parts.value.filter(p => p.index != null).length);
const pending = () => Object.values(cards.value).some(c => ["queued", "starting", "streaming", "waiting"].includes(c.submission?.status ?? ""));

function accept(items: UiCard[]) {
  cards.value = Object.fromEntries(items.map(c => [c.index, c]));
  clearTimeout(timer);
  if (pending()) timer = setTimeout(refresh, 4000);
}
async function refresh() {
  if (!count.value || busy.value) return;
  const n = ++seq;
  loading.value = true;
  try {
    const items = await api.get<UiCard[]>(path);
    if (seq === n) accept(items);
  } catch {
    if (seq === n) error.value = "暂时无法刷新交互内容";
  } finally {
    if (seq === n) loading.value = false;
  }
}
async function act(item: UiCard, values: Selection) {
  if (busy.value) return;
  busy.value = true;
  loading.value = false;
  error.value = "";
  const n = ++seq;
  const cancel = item.submission?.id;
  try {
    const headers = await chatTicketHeaders(props.convId, cancel ? "stop" : "send");
    const data = cancel ? {} : { revision: item.revision, request_id: crypto.randomUUID(), values };
    const items = await api.post<UiCard[]>(cancel ? path + "/" + cancel + "/cancel" : path, data, { headers });
    if (seq === n) accept(items);
  } catch (e) {
    error.value = e instanceof Error ? e.message : "操作失败，请重试";
  } finally {
    busy.value = false;
    if (n === seq) void refresh();
  }
}
watch(count, refresh, { immediate: true });
watch(() => props.live, () => void refresh());
watch(() => realtime.uiUpdate, event => {
  if ((!event.conversationId || event.conversationId === props.convId) &&
      (!event.messageId || event.messageId === props.message.id) &&
      (event.messageId || pending() || !event.conversationId)) void refresh();
});
onBeforeUnmount(() => { ++seq; clearTimeout(timer); });
</script>

<template>
  <template v-for="(part, i) in parts" :key="i">
    <slot v-if="part.text" :text="part.text" :last="i === parts.length - 1" />
    <InteractiveCard
      v-else-if="part.index != null && cards[part.index]"
      :key="cards[part.index].revision"
      :draft-key="['whitz.ui', userId, convId, message.id, cards[part.index].revision].join(':')"
      :item="cards[part.index]" :busy="busy" @act="act"
    />
    <p v-else class="my-3 text-sm text-fg-muted">{{ (part.pending && live) || loading ? "正在准备交互内容…" : "交互内容不可用，请参考文字说明。" }}</p>
  </template>
  <div v-if="error" class="mt-2 text-sm" role="alert">
    {{ error }} <button class="underline" @click="error = ''; refresh()">刷新</button>
  </div>
</template>
