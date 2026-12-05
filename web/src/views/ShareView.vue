<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { api } from "../api/client";
import MarkdownRenderer from "../components/chat/MarkdownRenderer.vue";
import AppIcon from "../components/ui/AppIcon.vue";
import Spinner from "../components/ui/Spinner.vue";
import { useAuthStore } from "../stores/auth";
import { useConversationsStore } from "../stores/conversations";
import type { PublicShareDetail } from "../types";

const route = useRoute();
const router = useRouter();
const auth = useAuthStore();
const convStore = useConversationsStore();

const token = computed(() => String(route.params.token ?? ""));
const loading = ref(true);
const error = ref<string | null>(null);
const share = ref<PublicShareDetail | null>(null);
const copied = ref(false);
const forking = ref(false);

async function loadShare() {
  loading.value = true;
  error.value = null;
  try {
    share.value = await api.get<PublicShareDetail>(`/public/shares/${encodeURIComponent(token.value)}`);
  } catch (e: any) {
    error.value = e?.detail ?? e?.message ?? "分享链接不存在、已过期或已被撤销";
  } finally {
    loading.value = false;
  }
}

async function copyAllMarkdown() {
  if (!share.value) return;
  const lines = [`# ${share.value.title}`, ""];
  for (const m of share.value.messages) {
    const label = m.role === "user" ? "用户" : "助手";
    lines.push(`## ${label}`);
    if (m.quotes?.length) {
      for (const q of m.quotes) {
        lines.push(`> ${q.text.replace(/\n/g, "\n> ")}`);
      }
      lines.push("");
    }
    lines.push(m.content || "");
    lines.push("");
  }
  await navigator.clipboard.writeText(lines.join("\n"));
  copied.value = true;
  window.setTimeout(() => {
    copied.value = false;
  }, 1800);
}

async function forkToMyChats() {
  if (!share.value || forking.value) return;
  if (!auth.isAuthenticated) {
    router.push({ name: "login", query: { redirect: route.fullPath } });
    return;
  }
  forking.value = true;
  try {
    const forked = await api.post<{ id: string }>(`/public/shares/${encodeURIComponent(token.value)}/fork`);
    await convStore.fetchList();
    router.push({ name: "chat-conversation", params: { id: forked.id } });
  } catch (e: any) {
    error.value = e?.detail ?? e?.message ?? "复制到我的对话失败";
  } finally {
    forking.value = false;
  }
}

onMounted(loadShare);
</script>

<template>
  <div class="min-h-screen bg-bg text-fg">
    <header class="sticky top-0 z-20 border-b border-border/70 bg-surface/90 backdrop-blur-md">
      <div class="mx-auto flex max-w-4xl items-center justify-between gap-3 px-4 py-3 sm:px-6">
        <div class="flex min-w-0 items-center gap-2.5">
          <span class="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-accent/15 text-accent font-semibold">
            W
          </span>
          <div class="min-w-0">
            <h1 class="truncate text-sm font-semibold sm:text-base">
              {{ share?.title ?? "只读对话分享" }}
            </h1>
            <p v-if="share" class="truncate text-xs text-fg-muted">
              由 {{ share.author_display_name }} 分享 · {{ share.messages.length }} 条消息 · 浏览 {{ share.view_count }} 次
            </p>
          </div>
        </div>
        <div class="flex shrink-0 items-center gap-2">
          <button
            v-if="share"
            type="button"
            class="inline-flex items-center gap-1.5 rounded-xl border border-border bg-surface px-3 py-1.5 text-xs font-medium text-fg hover:bg-surface-2"
            @click="copyAllMarkdown"
          >
            <AppIcon :name="copied ? 'check' : 'copy'" class="h-3.5 w-3.5" />
            {{ copied ? "已复制" : "复制 Markdown" }}
          </button>
          <button
            v-if="share"
            type="button"
            :disabled="forking"
            class="inline-flex items-center gap-1.5 rounded-xl bg-accent px-3 py-1.5 text-xs font-medium text-white hover:opacity-90 disabled:opacity-60"
            @click="forkToMyChats"
          >
            <Spinner v-if="forking" :size="13" />
            <span>{{ auth.isAuthenticated ? "在 Whitz 中继续对话" : "登录后继续对话" }}</span>
          </button>
        </div>
      </div>
    </header>

    <main class="mx-auto max-w-4xl px-4 py-6 sm:px-6">
      <div v-if="loading" class="flex items-center justify-center py-20 text-sm text-fg-muted gap-2">
        <Spinner :size="18" />
        <span>正在加载分享内容…</span>
      </div>

      <div
        v-else-if="error"
        class="mx-auto max-w-md rounded-2xl border border-border bg-surface p-6 text-center shadow-sm"
      >
        <p class="text-sm font-medium text-fg">{{ error }}</p>
        <router-link
          to="/"
          class="mt-4 inline-flex items-center rounded-xl bg-accent px-4 py-2 text-xs font-medium text-white"
        >
          返回 Whitz
        </router-link>
      </div>

      <div v-else-if="share" class="space-y-5">
        <div
          v-for="m in share.messages"
          :key="m.id"
          class="rounded-2xl border border-border/70 bg-surface p-4 sm:p-5"
          :class="m.role === 'user' ? 'bg-surface-2/50' : ''"
        >
          <div class="mb-2 flex items-center justify-between text-xs text-fg-muted">
            <span class="font-medium text-fg">{{ m.role === "user" ? "用户" : "Whitz 助手" }}</span>
            <span>{{ new Date(m.created_at).toLocaleString() }}</span>
          </div>

          <div v-if="m.quotes?.length" class="mb-3 space-y-1.5">
            <div
              v-for="(q, qi) in m.quotes"
              :key="qi"
              class="rounded-lg border-l-2 border-accent/60 bg-surface-2/80 px-3 py-1.5 text-xs text-fg-muted"
            >
              <span class="font-medium text-fg">{{ q.role === "user" ? "引用用户" : "引用助手" }}：</span>
              <span class="whitespace-pre-wrap">{{ q.text }}</span>
            </div>
          </div>

          <div v-if="m.attachments?.length" class="mb-3 flex flex-wrap gap-1.5">
            <span
              v-for="(att, ai) in m.attachments"
              :key="ai"
              class="inline-flex items-center gap-1 rounded-lg border border-border bg-surface-2 px-2 py-0.5 text-[11px] text-fg-muted"
            >
              {{ att.filename }}
            </span>
          </div>

          <details v-if="m.reasoning" class="mb-3 rounded-xl border border-border/60 bg-surface-2/40 px-3 py-2 text-xs">
            <summary class="cursor-pointer font-medium text-fg-muted">思考与工具过程</summary>
            <pre class="mt-2 whitespace-pre-wrap font-sans text-fg-muted">{{ m.reasoning }}</pre>
          </details>

          <div class="prose-sm max-w-none text-sm leading-relaxed">
            <MarkdownRenderer v-if="m.role === 'assistant'" :content="m.content" />
            <div v-else class="whitespace-pre-wrap text-fg">{{ m.content }}</div>
          </div>
        </div>
      </div>
    </main>
  </div>
</template>
