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
  messages: Message[];
}>();

const emit = defineEmits<{
  close: [];
}>();

const auth = useAuthStore();
const shareSensitiveEnabled = computed(() => Boolean(auth.user?.share_sensitive_check_enabled));

const loadedMessages = ref<Message[]>([]);
const selectableMessages = computed(() => {
  const source = props.messages.length ? props.messages : loadedMessages.value;
  return source.filter(
    (m) => (m.role === "user" || m.role === "assistant") && m.status === "completed",
  );
});

const selectedIds = ref<string[]>([]);
const title = ref("");
const expiresInHours = ref<number | null>(null);
const includeReasoning = ref(false);

const existingShares = ref<ConversationShare[]>([]);
const loadingShares = ref(false);
const checkingSensitive = ref(false);
const creating = ref(false);
const error = ref<string | null>(null);
const copiedToken = ref<string | null>(null);
const riskResult = ref<ShareSensitiveCheckResult | null>(null);

watch(
  () => props.open,
  async (val) => {
    if (!val) return;
    error.value = null;
    riskResult.value = null;
    loadedMessages.value = [];
    title.value = props.conversationTitle || "分享的对话";
    if (!props.messages.length && props.conversationId) {
      try {
        const detail = await api.get<ConversationDetail>(`/conversations/${props.conversationId}`);
        loadedMessages.value = detail.messages ?? [];
      } catch {
        loadedMessages.value = [];
      }
    }
    if (props.isMain) {
      selectedIds.value = [];
    } else {
      selectedIds.value = selectableMessages.value.map((m) => m.id);
    }
    await fetchExistingShares();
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

function toggleMessage(id: string) {
  riskResult.value = null;
  if (selectedIds.value.includes(id)) {
    selectedIds.value = selectedIds.value.filter((x) => x !== id);
  } else {
    selectedIds.value = [...selectedIds.value, id];
  }
}

function selectAllSide() {
  if (props.isMain) return;
  riskResult.value = null;
  selectedIds.value = selectableMessages.value.map((m) => m.id);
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

async function submitShare(bypassSensitiveCheck = false) {
  error.value = null;
  if (!selectedIds.value.length) {
    error.value = props.isMain
      ? "主聊天仅支持手动勾选指定消息分享，请至少勾选一条消息"
      : "请至少勾选一条消息";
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
      error.value = e?.detail ?? e?.message ?? "敏感信息检测失败";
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
  <BaseModal :open="open" title="分享只读对话链接" @close="emit('close')">
    <div class="space-y-4 text-sm">
      <div class="grid gap-3 sm:grid-cols-2">
        <div>
          <label class="mb-1 block text-xs font-medium text-fg-muted">分享标题</label>
          <input
            v-model="title"
            type="text"
            maxlength="200"
            class="w-full rounded-xl border border-border bg-surface-2 px-3 py-2 text-xs text-fg focus:border-accent focus:outline-none"
            placeholder="输入分享页标题"
          />
        </div>
        <div>
          <label class="mb-1 block text-xs font-medium text-fg-muted">有效期</label>
          <select
            v-model="expiresInHours"
            class="w-full rounded-xl border border-border bg-surface-2 px-3 py-2 text-xs text-fg focus:border-accent focus:outline-none"
          >
            <option :value="null">永久有效（可随时撤销）</option>
            <option :value="24">24 小时</option>
            <option :value="168">7 天</option>
            <option :value="720">30 天</option>
          </select>
        </div>
      </div>

      <label class="flex cursor-pointer items-center gap-2 text-xs text-fg-muted">
        <input v-model="includeReasoning" type="checkbox" class="rounded border-border" />
        <span>包含思考与工具过程</span>
      </label>

      <!-- Message selection list -->
      <div>
        <div class="mb-1.5 flex items-center justify-between gap-2">
          <span class="text-xs font-medium text-fg">
            勾选要分享的消息（已选 {{ selectedIds.length }} / {{ selectableMessages.length }}）
          </span>
          <div class="flex items-center gap-2 text-xs">
            <button
              v-if="!isMain"
              type="button"
              class="text-accent hover:underline"
              @click="selectAllSide"
            >
              全选
            </button>
            <span v-else class="text-[11px] text-fg-faint">主聊天不支持全选</span>
            <button
              type="button"
              class="text-fg-muted hover:text-fg"
              @click="clearSelection"
            >
              清空
            </button>
          </div>
        </div>

        <div class="max-h-52 space-y-1.5 overflow-y-auto rounded-xl border border-border bg-surface-2/60 p-2">
          <p v-if="!selectableMessages.length" class="py-6 text-center text-xs text-fg-faint">
            当前没有可分享的已完成消息
          </p>
          <label
            v-for="m in selectableMessages"
            :key="m.id"
            class="flex cursor-pointer items-start gap-2 rounded-lg px-2 py-1.5 text-xs hover:bg-surface"
          >
            <input
              type="checkbox"
              :checked="selectedIds.includes(m.id)"
              class="mt-0.5 rounded border-border"
              @change="toggleMessage(m.id)"
            />
            <div class="min-w-0 flex-1">
              <span class="font-medium text-fg">{{ m.role === "user" ? "用户" : "助手" }}：</span>
              <span class="line-clamp-2 text-fg-muted">{{ m.content || "[附件/非文本消息]" }}</span>
            </div>
          </label>
        </div>
      </div>

      <!-- Sensitive check status / risk warning -->
      <div
        v-if="riskResult && riskResult.has_risk"
        class="space-y-2 rounded-xl border border-amber-500/40 bg-amber-500/10 p-3 text-xs"
      >
        <div class="flex items-center justify-between gap-2">
          <span class="font-semibold text-amber-700 dark:text-amber-300">
            AI 敏感信息检测提示（风险等级：{{ riskResult.risk_level }}）
          </span>
          <span class="text-[11px] text-fg-faint">消耗 {{ riskResult.billed_tokens }} Tokens</span>
        </div>
        <p class="text-fg-muted">{{ riskResult.summary }}</p>
        <ul class="max-h-32 space-y-1 overflow-y-auto">
          <li
            v-for="(f, idx) in riskResult.findings"
            :key="idx"
            class="rounded-lg bg-surface/80 px-2.5 py-1.5"
          >
            <span class="font-medium text-fg">[{{ f.category }}]</span>
            <span v-if="f.excerpt" class="ml-1 font-mono text-[11px] text-fg-muted">“{{ f.excerpt }}”</span>
            <p class="mt-0.5 text-[11px] text-fg-muted">{{ f.reason }}</p>
          </li>
        </ul>
        <div class="flex justify-end gap-2 pt-1">
          <BaseButton variant="soft" size="sm" rounded="full" @click="riskResult = null">
            返回调整勾选
          </BaseButton>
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

      <p v-if="error" role="alert" class="text-xs text-danger">{{ error }}</p>

      <!-- Existing shares -->
      <div v-if="loadingShares || existingShares.length" class="border-t border-border/60 pt-3">
        <p class="mb-2 text-xs font-medium text-fg-muted">已创建的分享链接</p>
        <div v-if="loadingShares" class="flex items-center gap-1.5 text-xs text-fg-faint">
          <Spinner :size="13" />
          <span>加载中…</span>
        </div>
        <div v-else class="max-h-36 space-y-1.5 overflow-y-auto">
          <div
            v-for="s in existingShares"
            :key="s.id"
            class="flex items-center justify-between gap-2 rounded-xl border border-border/60 bg-surface-2/40 px-3 py-2 text-xs"
          >
            <div class="min-w-0">
              <div class="flex items-center gap-1.5">
                <span class="truncate font-medium text-fg">{{ s.title }}</span>
                <BaseBadge v-if="s.is_revoked" tone="gray">已撤销</BaseBadge>
              </div>
              <p class="text-[11px] text-fg-faint">
                {{ s.message_count }} 条消息 · 浏览 {{ s.view_count }} 次
              </p>
            </div>
            <div v-if="!s.is_revoked" class="flex shrink-0 items-center gap-1.5">
              <button
                type="button"
                class="rounded-lg border border-border px-2 py-1 text-[11px] hover:bg-surface"
                @click="copyShareUrl(s.token)"
              >
                <AppIcon :name="copiedToken === s.token ? 'check' : 'copy'" class="inline h-3 w-3 mr-0.5" />
                {{ copiedToken === s.token ? "已复制" : "复制" }}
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
      </div>
    </div>

    <template #footer>
      <BaseButton variant="soft" rounded="full" @click="emit('close')">关闭</BaseButton>
      <BaseButton
        v-if="!riskResult"
        variant="primary"
        rounded="full"
        :loading="checkingSensitive || creating"
        @click="submitShare(false)"
      >
        {{ checkingSensitive ? "正在检测敏感信息…" : "生成并复制分享链接" }}
      </BaseButton>
    </template>
  </BaseModal>
</template>
