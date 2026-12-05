<script setup lang="ts">
import { computed, ref } from "vue";
import type { ConversationFile, GeneratedImageItem } from "../../types";
import { useFilesStore } from "../../stores/files";
import AppIcon from "../ui/AppIcon.vue";

const props = defineProps<{
  item: GeneratedImageItem;
}>();

const emit = defineEmits<{
  preview: [file: ConversationFile];
  download: [file: ConversationFile];
}>();

const filesStore = useFilesStore();
const refreshed = ref(false);
const imgLoadError = ref(false);

const cssAspectRatio = computed(() => {
  const raw = (props.item.aspect_ratio || "1:1").trim();
  const parts = raw.split(":");
  if (parts.length === 2) {
    const w = Number(parts[0]);
    const h = Number(parts[1]);
    if (Number.isFinite(w) && Number.isFinite(h) && w > 0 && h > 0) {
      return `${w} / ${h}`;
    }
  }
  return "1 / 1";
});

const resolvedFile = computed<ConversationFile | null>(() => {
  if (!props.item.file_id) return null;
  const fromStore = filesStore.files.find((f) => f.id === props.item.file_id);
  if (fromStore) return fromStore;
  return {
    id: props.item.file_id,
    conversation_id: "",
    filename: props.item.filename || "generated.png",
    ext: props.item.ext || ".png",
    mime_type: props.item.mime_type || "image/png",
    category: "image",
    size_bytes: props.item.size_bytes || 0,
    status: "ready",
    source: "assistant",
    index_status: "ready",
    created_at: new Date().toISOString(),
    preview_url: props.item.preview_url || null,
    thumb_url: props.item.thumb_url || null,
    preview_expires_at: props.item.preview_expires_at || null,
    is_global: true,
    updated_at: new Date().toISOString(),
  };
});

const displayUrl = computed(() => {
  if (imgLoadError.value) return null;
  const f = resolvedFile.value;
  return f?.preview_url || f?.thumb_url || props.item.preview_url || props.item.thumb_url || null;
});

async function onImgError() {
  const f = resolvedFile.value;
  if (f && !refreshed.value) {
    refreshed.value = true;
    try {
      await filesStore.ensureFreshUrl(f, true);
      return;
    } catch {
      // fall through
    }
  }
  imgLoadError.value = true;
}
</script>

<template>
  <div
    class="group relative w-full max-w-[360px] overflow-hidden rounded-2xl border border-line bg-surface"
    :style="{ aspectRatio: cssAspectRatio }"
  >
    <!-- Generating State: Exact same box dimensions & position -->
    <div
      v-if="item.status === 'generating'"
      class="flex h-full w-full flex-col items-center justify-center gap-3 bg-canvas/70 p-4"
    >
      <div class="absolute inset-0 animate-pulse bg-gradient-to-br from-accent/5 via-transparent to-accent/10" />
      <div class="relative flex h-11 w-11 items-center justify-center rounded-2xl bg-accent-weak text-accent">
        <AppIcon name="sparkles" class="h-5 w-5 animate-spin" :stroke-width="1.9" />
      </div>
      <div class="relative text-center">
        <p class="text-[13px] font-medium text-fg">正在生成图片…</p>
        <p class="mt-0.5 text-[11px] text-fg-faint">{{ item.aspect_ratio || "1:1" }}</p>
      </div>
    </div>

    <!-- Failed State -->
    <div
      v-else-if="item.status === 'failed'"
      class="flex h-full w-full flex-col items-center justify-center gap-2 bg-danger-weak/40 p-4 text-center"
    >
      <AppIcon name="alert-triangle" class="h-6 w-6 text-danger" />
      <p class="text-[13px] font-medium text-danger">图片生成失败</p>
      <p v-if="item.error" class="line-clamp-3 text-[12px] text-fg-muted">{{ item.error }}</p>
    </div>

    <!-- Completed State: Same box, image fills cleanly -->
    <template v-else-if="displayUrl">
      <button
        type="button"
        class="focus-ring block h-full w-full cursor-zoom-in"
        :title="item.filename || '点击查看大图'"
        @click="resolvedFile && emit('preview', resolvedFile)"
      >
        <img
          :src="displayUrl"
          :alt="item.prompt || item.filename || '生成的图片'"
          class="h-full w-full object-cover"
          @error="onImgError"
        />
      </button>
      <div
        v-if="resolvedFile"
        class="pointer-events-none absolute inset-x-0 bottom-0 flex items-center justify-between bg-gradient-to-t from-black/60 via-black/25 to-transparent px-3 py-2 opacity-0 transition-opacity group-hover:opacity-100"
      >
        <span class="truncate text-[11px] text-white/90">{{ item.filename }}</span>
        <button
          type="button"
          class="pointer-events-auto rounded-lg bg-black/45 px-2 py-1 text-[11px] font-medium text-white hover:bg-black/65"
          @click.stop="emit('download', resolvedFile)"
        >
          下载
        </button>
      </div>
    </template>
  </div>
</template>
