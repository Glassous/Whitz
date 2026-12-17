<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { injectHtmlTheme } from "../../lib/htmlTheme";
import { useCanvasStore } from "../../stores/canvas";
import AppIcon from "../ui/AppIcon.vue";
import BaseButton from "../ui/BaseButton.vue";
import Spinner from "../ui/Spinner.vue";
import MarkdownRenderer from "./MarkdownRenderer.vue";

const emit = defineEmits<{
  close: [];
  "ai-rewrite": [payload: { canvasId: string; title: string; version: number; selectedText: string; instruction: string }];
}>();

const canvasStore = useCanvasStore();

const mode = ref<"preview" | "edit" | "split">("split");
const draft = ref("");
const titleDraft = ref("");
const dirty = ref(false);
const showHistory = ref(false);
const copied = ref(false);

// Inline selection AI rewrite state
const editorRef = ref<HTMLTextAreaElement | null>(null);
const selectedText = ref("");
const customInstruction = ref("");

const active = computed(() => canvasStore.activeCanvas);

watch(
  () => [active.value?.id, active.value?.version, active.value?.content] as const,
  ([id, _ver, content]) => {
    if (!id) return;
    draft.value = content ?? "";
    titleDraft.value = active.value?.title ?? "";
    dirty.value = false;
    selectedText.value = "";
  },
  { immediate: true },
);

const isHtmlLike = computed(() => {
  const k = active.value?.kind;
  return k === "html" || k === "svg";
});

const themedHtmlSrcdoc = computed(() => {
  const raw = draft.value || "";
  if (active.value?.kind === "svg") {
    return `<!doctype html><html><body style="margin:0;display:flex;align-items:center;justify-content:center;min-height:100vh;background:transparent;">${raw}</body></html>`;
  }
  const isDark = typeof document !== "undefined" && document.documentElement.classList.contains("dark");
  return injectHtmlTheme(raw, isDark);
});

const markdownPreviewSource = computed(() => {
  const k = active.value?.kind;
  if (k === "mermaid") {
    return "```mermaid\n" + (draft.value || "") + "\n```";
  }
  if (k === "code" || k === "json" || k === "csv") {
    const lang = active.value?.language || (k === "json" ? "json" : k === "csv" ? "csv" : "");
    return "```" + lang + "\n" + (draft.value || "") + "\n```";
  }
  return draft.value || "";
});

function onInput() {
  dirty.value = true;
}

function onSelectText() {
  const el = editorRef.value;
  if (!el) return;
  const start = el.selectionStart ?? 0;
  const end = el.selectionEnd ?? 0;
  if (end > start) {
    selectedText.value = el.value.slice(start, end).trim();
  } else {
    selectedText.value = "";
  }
}

async function handleSave() {
  if (!active.value) return;
  const res = await canvasStore.saveCanvas(active.value.id, {
    title: titleDraft.value.trim() || active.value.title,
    content: draft.value,
    base_version: active.value.version,
    summary: "用户手动编辑保存",
  });
  if (res) {
    dirty.value = false;
  }
}

function triggerAiRewrite(instruction: string) {
  if (!active.value || !selectedText.value.trim()) return;
  emit("ai-rewrite", {
    canvasId: active.value.id,
    title: active.value.title,
    version: active.value.version,
    selectedText: selectedText.value,
    instruction,
  });
  customInstruction.value = "";
  selectedText.value = "";
}

async function copyAll() {
  try {
    await navigator.clipboard.writeText(draft.value);
    copied.value = true;
    setTimeout(() => (copied.value = false), 1500);
  } catch {
    // ignore
  }
}

function downloadFile() {
  if (!active.value) return;
  const extMap: Record<string, string> = {
    markdown: "md",
    html: "html",
    svg: "svg",
    mermaid: "mmd",
    json: "json",
    csv: "csv",
    code: active.value.language || "txt",
  };
  const ext = extMap[active.value.kind] || "txt";
  const blob = new Blob([draft.value], { type: "text/plain;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `${active.value.title || "canvas"}.${ext}`;
  a.click();
  URL.revokeObjectURL(url);
}
</script>

<template>
  <div class="flex h-full flex-col bg-canvas">
    <!-- Top Toolbar -->
    <div class="flex flex-wrap items-center justify-between gap-2 border-b border-border px-3.5 py-2.5">
      <div class="flex min-w-0 flex-1 items-center gap-2">
        <input
          v-model="titleDraft"
          class="min-w-0 flex-1 truncate rounded-lg bg-transparent px-1.5 py-0.5 text-[14px] font-semibold text-fg outline-none focus:bg-surface"
          @input="onInput"
        />
        <span v-if="active" class="shrink-0 rounded-full bg-surface px-2 py-0.5 font-mono text-[11px] text-fg-muted">
          v{{ active.version }} · {{ active.kind }}
        </span>
      </div>

      <div class="flex items-center gap-1.5">
        <!-- Mode Switch -->
        <div class="flex rounded-full bg-surface p-0.5 text-[11.5px]">
          <button
            v-for="m in (['preview', 'split', 'edit'] as const)"
            :key="m"
            type="button"
            class="rounded-full px-2.5 py-1 transition-colors"
            :class="mode === m ? 'bg-canvas font-medium text-fg shadow-xs' : 'text-fg-muted hover:text-fg'"
            @click="mode = m"
          >
            {{ m === "preview" ? "预览" : m === "split" ? "双栏" : "编辑" }}
          </button>
        </div>

        <BaseButton
          v-if="dirty"
          size="sm"
          rounded="full"
          :loading="canvasStore.saving"
          @click="handleSave"
        >
          保存
        </BaseButton>
        <BaseButton size="sm" variant="ghost" rounded="full" @click="showHistory = !showHistory">
          历史
        </BaseButton>
        <BaseButton size="sm" variant="ghost" rounded="full" @click="copyAll">
          {{ copied ? "已复制" : "复制" }}
        </BaseButton>
        <BaseButton size="sm" variant="ghost" rounded="full" @click="downloadFile">
          导出
        </BaseButton>
        <button
          type="button"
          class="flex h-7 w-7 items-center justify-center rounded-full text-fg-muted hover:bg-hover hover:text-fg"
          title="关闭画布"
          @click="emit('close')"
        >
          <AppIcon name="close" class="h-4 w-4" />
        </button>
      </div>
    </div>

    <!-- Error banner -->
    <div v-if="canvasStore.error" class="bg-danger-weak px-3.5 py-2 text-[12px] text-danger">
      {{ canvasStore.error }}
    </div>

    <!-- Version History Drawer -->
    <div
      v-if="showHistory && active?.revisions?.length"
      class="max-h-44 overflow-y-auto border-b border-border bg-sidebar px-3.5 py-2 text-[12px]"
    >
      <div class="mb-1.5 flex items-center justify-between">
        <span class="font-medium text-fg">版本历史</span>
        <button type="button" class="text-fg-muted hover:text-fg" @click="showHistory = false">收起</button>
      </div>
      <div class="space-y-1">
        <div
          v-for="rev in active.revisions"
          :key="rev.id"
          class="flex items-center justify-between gap-2 rounded-xl px-2.5 py-1.5 hover:bg-hover"
        >
          <div class="min-w-0">
            <span class="font-mono font-semibold text-fg">v{{ rev.version }}</span>
            <span class="ml-1.5 text-fg-muted">{{ rev.author === "agent" ? "AI" : "我" }} · {{ rev.summary }}</span>
          </div>
          <BaseButton
            v-if="rev.version !== active.version"
            size="sm"
            variant="soft"
            rounded="full"
            @click="canvasStore.revertCanvas(active.id, rev.version)"
          >
            回滚
          </BaseButton>
        </div>
      </div>
    </div>

    <!-- Inline Selection AI Rewrite Bar -->
    <div
      v-if="selectedText && active"
      class="flex flex-wrap items-center gap-1.5 border-b border-border bg-brand-weak/40 px-3.5 py-2 text-[12px]"
    >
      <span class="font-medium text-fg">已选中 {{ selectedText.length }} 字，AI 局部协同改写：</span>
      <BaseButton size="sm" variant="soft" rounded="full" @click="triggerAiRewrite('润色这段文字，使其更专业流畅')">
        润色
      </BaseButton>
      <BaseButton size="sm" variant="soft" rounded="full" @click="triggerAiRewrite('精简压缩这段内容，保留核心要点')">
        精简
      </BaseButton>
      <BaseButton size="sm" variant="soft" rounded="full" @click="triggerAiRewrite('扩写补充细节与示例')">
        扩写
      </BaseButton>
      <BaseButton size="sm" variant="soft" rounded="full" @click="triggerAiRewrite('检查并修复这段代码或逻辑中的问题')">
        修复
      </BaseButton>
      <form
        class="flex min-w-[180px] flex-1 items-center gap-1"
        @submit.prevent="customInstruction.trim() && triggerAiRewrite(customInstruction.trim())"
      >
        <input
          v-model="customInstruction"
          placeholder="输入自定义改写指令后回车…"
          class="w-full rounded-full bg-canvas px-2.5 py-1 text-[12px] text-fg outline-none ring-1 ring-border focus:ring-brand"
        />
      </form>
    </div>

    <!-- Main Body -->
    <div v-if="canvasStore.loading" class="flex flex-1 items-center justify-center">
      <Spinner />
    </div>
    <div v-else-if="!active" class="flex flex-1 items-center justify-center p-6 text-center text-[13px] text-fg-muted">
      尚未选择画布
    </div>
    <div v-else class="flex min-h-0 flex-1 overflow-hidden">
      <!-- Editor Pane -->
      <div
        v-if="mode === 'edit' || mode === 'split'"
        class="flex min-h-0 flex-1 flex-col border-border"
        :class="mode === 'split' ? 'border-r' : ''"
      >
        <textarea
          ref="editorRef"
          v-model="draft"
          spellcheck="false"
          class="h-full w-full flex-1 resize-none bg-canvas p-4 font-mono text-[13px] leading-relaxed text-fg outline-none"
          placeholder="在此手动编辑，或选中任意文本让 AI 局部协同改写…"
          @input="onInput"
          @mouseup="onSelectText"
          @keyup="onSelectText"
        />
      </div>

      <!-- Preview Pane -->
      <div
        v-if="mode === 'preview' || mode === 'split'"
        class="min-h-0 flex-1 overflow-auto bg-canvas"
      >
        <iframe
          v-if="isHtmlLike"
          :srcdoc="themedHtmlSrcdoc"
          sandbox="allow-scripts"
          class="h-full w-full border-0 bg-canvas"
        />
        <div v-else class="p-4">
          <MarkdownRenderer :content="markdownPreviewSource" />
        </div>
      </div>
    </div>
  </div>
</template>
