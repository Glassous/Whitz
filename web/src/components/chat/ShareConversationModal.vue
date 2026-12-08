<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { api } from "../../api/client";
import { useAuthStore } from "../../stores/auth";
import type {
  ConversationDetail,
  ConversationShare,
  Message,
  ShareSensitiveCheckResult,
} from "../../types";
import AppIcon from "../ui/AppIcon.vue";
import BaseBadge from "../ui/BaseBadge.vue";
import BaseButton from "../ui/BaseButton.vue";
import BaseModal from "../ui/BaseModal.vue";
import Spinner from "../ui/Spinner.vue";

const props = defineProps<{
  open: boolean;
  conversationId: string;
  conversationTitle: string;
  isMain: boolean;
}>();

const emit = defineEmits<{
  close: [];
}>();

const auth = useAuthStore();
const shareSensitiveEnabled = computed(() => Boolean(auth.user?.share_sensitive_check_enabled));

// Always load the FULL conversation here: the chat view only holds the latest pages.
const loadedMessages = ref<Message[]>([]);
const loadingMessages = ref(false);
const selectableMessages = computed(() =>
  loadedMessages.value.filter(
    (m) => (m.role === "user" || m.role === "assistant") && m.status === "completed",
  ),
);

const selectedIds = ref<string[]>([]);
const selectedSet = computed(() => new Set(selectedIds.value));
const title = ref("");
const expiresInHours = ref<number | null>(null);
const includeReasoning = ref(false);
const query = ref("");
let lastToggledId: string | null = null;

const filteredMessages = computed(() => {
  const q = query.value.trim().toLowerCase();
  if (!q) return selectableMessages.value;
  return selectableMessages.value.filter((m) => (m.content ?? "").toLowerCase().includes(q));
});

const existingShares = ref<ConversationShare[]>([]);
const loadingShares = ref(false);
const checkingSensitive = ref(false);
const creating = ref(false);
const error = ref<string | null>(null);
const copiedToken = ref<string | null>(null);
const riskResult = ref<ShareSensitiveCheckResult | null>(null);

const EXPIRY_OPTIONS: { label: string; value: number | null }[] = [
  { label: "永久", value: null },
  { label: "24 小时", value: 24 },
  { label: "7 �?, value: 168 },
  { label: "30 �?, value: 720 },
];

watch(
  () => props.open,
  async (val) => {
    if (!val) return;
    error.value = null;
    riskResult.value = null;
    loadedMessages.value = [];
    selectedIds.value = [];
    query.value = "";
    lastToggledId = null;
    title.value = props.conversationTitle || "分享的对�?;
    void fetchExistingShares();
    if (props.conversationId) {
      loadingMessages.value = true;
      try {
        const detail = await api.get<ConversationDetail>(`/conversations/${props.conversationId}`);
        loadedMessages.value = detail.messages ?? [];
      } catch {
        loadedMessages.value = [];
      } finally {
        loadingMessages.value = false;
      }
    }
    if (!props.isMain) {
      selectedIds.value = selectableMessages.value.map((m) => m.id);
    }
  },
);

async function fetchExistingShares() {
  if (!props.conversationId) return;
  loadingShares.value = true;
  try {
    existingShares.value = await api.get<ConversationShare[]>(
      `/conversations/${props.conversationId}/shares`,
    );
  } catch {
    existingShares.value = [];
  } finally {
    loadingShares.value = false;
  }
}

function toggleMessage(id: string, shift = false) {
  riskResult.value = null;
  const list = filteredMessages.value;
  if (shift && lastToggledId && lastToggledId !== id) {
    const a = list.findIndex((m) => m.id === lastToggledId);
    const b = list.findIndex((m) => m.id === id);
    if (a >= 0 && b >= 0) {
      const [from, to] = a < b ? [a, b] : [b, a];
      const next = new Set(selectedIds.value);
      const turnOn = !selectedSet.value.has(id);
      for (let i = from; i <= to; i++) {
        if (turnOn) next.add(list[i].id);
        else next.delete(list[i].id);
      }
      selectedIds.value = selectableMessages.value.filter((m) => next.has(m.id)).map((m) => m.id);
      lastToggledId = id;
      return;
    }
  }
  if (selectedSet.value.has(id)) {
    selectedIds.value = selectedIds.value.filter((x) => x !== id);
  } else {
    selectedIds.value = [...selectedIds.value, id];
  }
  lastToggledId = id;
}

function selectAllSide() {
  if (props.isMain) return;
  riskResult.value = null;
  selectedIds.value = selectableMessages.value.map((m) => m.id);
}

function selectFiltered() {
  riskResult.value = null;
  const next = new Set(selectedIds.value);
  for (const m of filteredMessages.value) next.add(m.id);
  selectedIds.value = selectableMessages.value.filter((m) => next.has(m.id)).map((m) => m.id);
}

function clearSelection() {
  riskResult.value = null;
  selectedIds.value = [];
}

const isAllSelectedSide = computed(
  () =>
    !props.isMain &&
    selectableMessages.value.length > 0 &&
    selectedIds.value.length === selectableMessages.value.length,
);

function formatTime(iso?: string | null): string {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getMonth() + 1}/${d.getDate()} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

async function submitShare(bypassSensitiveCheck = false) {
  error.value = null;
  if (!selectedIds.value.length) {
    error.value = props.isMain
      ? "主聊天仅支持手动勾选指定消息分享，请至少勾选一条消�?
      : "请至少勾选一条消�?;
    return;
  }

  if (shareSensitiveEnabled.value && !bypassSensitiveCheck) {
    checkingSensitive.value = true;
    try {
      const checkRes = await api.post<ShareSensitiveCheckResult>(
        `/conversations/${props.conversationId}/shares/check-sensitive`,
        {
          selected_message_ids: selectedIds.value,
          select_all: isAllSelectedSide.value,
          include_reasoning: includeReasoning.value,
        },
      );
      if (checkRes.has_risk) {
        riskResult.value = checkRes;
        return;
      }
    } catch (e: any) {
      error.value = e?.detail ?? e?.message ?? "敏感信息检测失�?;
      return;
    } finally {
      checkingSensitive.value = false;
    }
  }

  creating.value = true;
  try {
    const created = await api.post<ConversationShare>(
      `/conversations/${props.conversationId}/shares`,
      {
        title: title.value.trim() || undefined,
        selected_message_ids: selectedIds.value,
        select_all: isAllSelectedSide.value,
        expires_in_hours: expiresInHours.value,
        include_reasoning: includeReasoning.value,
      },
    );
    existingShares.value = [created, ...existingShares.value];
    riskResult.value = null;
    await copyShareUrl(created.token);
  } catch (e: any) {
    error.value = e?.detail ?? e?.message ?? "生成分享链接失败";
  } finally {
    creating.value = false;
  }
}

function shareUrl(token: string): string {
  return `${window.location.origin}/share/${token}`;
}

async function copyShareUrl(token: string) {
  await navigator.clipboard.writeText(shareUrl(token));
  copiedToken.value = token;
  window.setTimeout(() => {
    if (copiedToken.value === token) copiedToken.value = null;
  }, 1800);
}

async function revokeShare(shareId: string) {
  await api.delete(`/shares/${shareId}`);
  existingShares.value = existingShares.value.map((s) =>
    s.id === shareId ? { ...s, is_revoked: true } : s,
  );
}
</script>

<template>
  <BaseModal :open="open" title="分享只读对话链接" width="64rem" flush @close="emit('close')">
    <div class="grid min-h-0 flex-1 gap-0 overflow-y-auto text-sm lg:overflow-hidden lg:grid-cols-[19rem_minmax(0,1fr)]">
      <!-- Left: settings + existing shares -->
      <aside
        class="custom-scrollbar flex max-h-[34dvh] min-h-0 flex-col gap-5 overflow-y-auto px-6 py-3 lg:max-h-none lg:border-r lg:border-border/60"
      >
        <section class="space-y-3">
          <div>
            <label class="mb-1.5 block text-xs font-medium text-fg-muted">分享标题</label>
            <input
              v-model="title"
              type="text"
              maxlength="200"
              class="w-full rounded-xl border border-border bg-surface-2 px-3 py-2 text-sm text-fg focus:border-accent focus:outline-none"
              placeholder="输入分享页标�?
            />
          </div>
          <div>
            <label class="mb-1.5 block text-xs font-medium text-fg-muted">有效�?/label>
            <div class="grid grid-cols-4 gap-1 rounded-xl bg-surface-2 p-1 lg:grid-cols-2">
              <button
                v-for="opt in EXPIRY_OPTIONS"
                :key="String(opt.value)"
                type="button"
                class="rounded-lg px-2 py-1.5 text-xs transition-colors"
                :class="
                  expiresInHours === opt.value
                    ? 'bg-canvas font-medium text-fg shadow-sm dark:bg-[#232321]'
                    : 'text-fg-muted hover:text-fg'
                "
                @click="expiresInHours = opt.value"
              >
                {{ opt.label }}
              </button>
            </div>
            <p class="mt-1 text-[11px] text-fg-faint">任何时候都可以在下方撤销链接</p>
          </div>
          <label
            class="flex cursor-pointer items-start gap-2.5 rounded-xl border border-border/60 bg-surface-2/50 px-3 py-2.5 text-xs text-fg-muted hover:bg-surface-2"
          >
            <input v-model="includeReasoning" type="checkbox" class="mt-0.5 rounded border-border" />
            <span>
              <span class="block font-medium text-fg">包含思考与工具过程</span>
              <span class="text-[11px] text-fg-faint">默认只分享对话正�?/span>
            </span>
          </label>
        </section>

        <section v-if="loadingShares || existingShares.length">
          <p class="mb-2 text-xs font-medium text-fg-muted">已创建的分享链接</p>
          <div v-if="loadingShares" class="flex items-center gap-1.5 text-xs text-fg-faint">
            <Spinner :size="13" />
            <span>加载中�?/span>
          </div>
          <div v-else class="space-y-1.5">
            <div
              v-for="s in existingShares"
              :key="s.id"
              class="rounded-xl border border-border/60 bg-surface-2/40 px-3 py-2 text-xs"
            >
              <div class="flex items-center gap-1.5">
                <span class="truncate font-medium text-fg">{{ s.title }}</span>
                <BaseBadge v-if="s.is_revoked" tone="gray">已撤销</BaseBadge>
              </div>
              <p class="mt-0.5 text-[11px] text-fg-faint">
                {{ s.message_count }} 条消�?· 浏览 {{ s.view_count }} �?              </p>
              <div v-if="!s.is_revoked" class="mt-1.5 flex items-center gap-1.5">
                <button
                  type="button"
                  class="rounded-lg border border-border px-2 py-1 text-[11px] hover:bg-surface"
                  @click="copyShareUrl(s.token)"
                >
                  <AppIcon
                    :name="copiedToken === s.token ? 'check' : 'copy'"
                    class="mr-0.5 inline h-3 w-3"
                  />
                  {{ copiedToken === s.token ? "已复�? : "复制链接" }}
                </button>
                <button
                  type="button"
                  class="rounded-lg px-2 py-1 text-[11px] text-danger hover:bg-danger/10"
                  @click="revokeShare(s.id)"
                >
                  撤销
                </button>
              </div>
            </div>
          </div>
        </section>
      </aside>

      <!-- Right: message picker -->
      <section class="flex min-h-0 flex-col px-6 py-3 lg:h-[min(62dvh,560px)]">
        <div class="mb-2 flex flex-wrap items-center justify-between gap-2">
          <span class="text-xs font-medium text-fg">
            选择要分享的消息
            <span class="ml-1 rounded-full bg-accent-weak px-2 py-0.5 text-[11px] text-accent">
              已�?{{ selectedIds.length }} / {{ selectableMessages.length }}
            </span>
          </span>
          <div class="flex items-center gap-3 text-xs">
            <button v-if="!isMain" type="button" class="text-accent hover:underline" @click="selectAllSide">
              全�?            </button>
            <button
              v-if="query.trim() && filteredMessages.length"
              type="button"
              class="text-accent hover:underline"
              @click="selectFiltered"
            >
              选中搜索结果 ({{ filteredMessages.length }})
            </button>
            <button type="button" class="text-fg-muted hover:text-fg" @click="clearSelection">清空</button>
          </div>
        </div>

        <div class="relative mb-2">
          <input
            v-model="query"
            type="search"
            placeholder="搜索消息内容�?
            class="w-full rounded-xl border border-border bg-surface-2 py-2 pl-3 pr-3 text-xs text-fg focus:border-accent focus:outline-none"
          />
        </div>
        <p v-if="isMain" class="mb-2 text-[11px] text-fg-faint">主聊天不支持全选，请手动勾选；按住 Shift 可连选一段�?/p>
        <p v-else class="mb-2 text-[11px] text-fg-faint">点击勾选消息；按住 Shift 点击可连选一段�?/p>

        <div
          class="custom-scrollbar min-h-[16rem] flex-1 space-y-1.5 overflow-y-auto rounded-2xl border border-border bg-surface-2/50 p-2"
        >
          <div v-if="loadingMessages" class="flex items-center justify-center gap-2 py-12 text-xs text-fg-faint">
            <Spinner :size="14" />
            <span>正在加载完整对话�?/span>
          </div>
          <p
            v-else-if="!filteredMessages.length"
            class="py-12 text-center text-xs text-fg-faint"
          >
            {{ query.trim() ? "没有匹配的消�? : "当前没有可分享的已完成消�? }}
          </p>
          <label
            v-for="m in filteredMessages"
            :key="m.id"
            class="flex cursor-pointer items-start gap-3 rounded-xl border px-3 py-2.5 text-xs transition-colors"
            :class="
              selectedSet.has(m.id)
                ? 'border-accent/40 bg-accent-weak/60'
                : 'border-transparent hover:bg-surface'
            "
          >
            <input
              type="checkbox"
              :checked="selectedSet.has(m.id)"
              class="mt-0.5 h-4 w-4 shrink-0 rounded border-border"
              @click.prevent="toggleMessage(m.id, ($event as MouseEvent).shiftKey)"
            />
            <div class="min-w-0 flex-1">
              <div class="mb-0.5 flex items-center gap-2">
                <span
                  class="rounded-full px-2 py-0.5 text-[10px] font-medium"
                  :class="m.role === 'user' ? 'bg-primary/10 text-fg' : 'bg-accent-weak text-accent'"
                >
                  {{ m.role === "user" ? "用户" : "助手" }}
                </span>
                <span class="text-[11px] text-fg-faint">{{ formatTime(m.created_at) }}</span>
              </div>
              <p class="line-clamp-3 whitespace-pre-wrap break-words text-[13px] leading-relaxed text-fg-muted">
                {{ m.content || "[附件/非文本消息]" }}
              </p>
            </div>
          </label>
        </div>
      </section>
    </div>

    <!-- Sensitive check status / risk warning -->
    <div
      v-if="riskResult && riskResult.has_risk"
      class="mx-6 mb-2 space-y-2 rounded-xl border border-amber-500/40 bg-amber-500/10 p-3 text-xs"
    >
      <div class="flex items-center justify-between gap-2">
        <span class="font-semibold text-amber-700 dark:text-amber-300">
          AI 敏感信息检测提示（风险等级：{{ riskResult.risk_level }}�?        </span>
        <span class="text-[11px] text-fg-faint">消�?{{ riskResult.billed_tokens }} Tokens</span>
      </div>
      <p class="text-fg-muted">{{ riskResult.summary }}</p>
      <ul class="custom-scrollbar max-h-32 space-y-1 overflow-y-auto">
        <li
          v-for="(f, idx) in riskResult.findings"
          :key="idx"
          class="rounded-lg bg-surface/80 px-2.5 py-1.5"
        >
          <span class="font-medium text-fg">[{{ f.category }}]</span>
          <span v-if="f.excerpt" class="ml-1 font-mono text-[11px] text-fg-muted">“{{ f.excerpt }}�?/span>
          <p class="mt-0.5 text-[11px] text-fg-muted">{{ f.reason }}</p>
        </li>
      </ul>
      <div class="flex justify-end gap-2 pt-1">
        <BaseButton variant="soft" size="sm" rounded="full" @click="riskResult = null">
          返回调整勾�?        </BaseButton>
        <BaseButton
          variant="primary"
          size="sm"
          rounded="full"
          :loading="creating"
          @click="submitShare(true)"
        >
          确认仍然分享
        </BaseButton>
      </div>
    </div>

    <p v-if="error" role="alert" class="mx-6 mb-2 text-xs text-danger">{{ error }}</p>

    <template #footer>
      <span class="mr-auto self-center text-xs text-fg-faint">
        将分�?{{ selectedIds.length }} 条消�?· {{ EXPIRY_OPTIONS.find((o) => o.value === expiresInHours)?.label }}有效
      </span>
      <BaseButton variant="soft" rounded="full" @click="emit('close')">关闭</BaseButton>
      <BaseButton
        v-if="!riskResult"
        variant="primary"
        rounded="full"
        :loading="checkingSensitive || creating"
        :disabled="loadingMessages"
        @click="submitShare(false)"
      >
        {{ checkingSensitive ? "正在检测敏感信息�? : "生成并复制分享链�? }}
      </BaseButton>
    </template>
  </BaseModal>
</template>
