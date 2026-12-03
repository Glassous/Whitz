<script setup lang="ts">
import { computed, nextTick, ref, watch } from "vue";
import {
  ACCEPT_ATTR,
  MAX_FILES_PER_CONVERSATION,
  SUPPORTED_TYPES_SUMMARY,
  categoryLabel,
  formatFileSize,
  validateDragItems,
} from "../../lib/fileTypes";
import { isMemoryCitation } from "../../lib/memoryVisibility";
import type {
  CitationItem,
  ConversationFile,
  DeliverableTarget,
  LibraryFileItem,
  Plan,
  PlanItem,
  PreviewTarget,
  ReasoningBlock,
  TaskPanelTab,
  UploadTask,
} from "../../types";
import { useFilesStore } from "../../stores/files";
import { useAuthStore } from "../../stores/auth";
import { api } from "../../api/client";
import BaseButton from "../ui/BaseButton.vue";
import AppIcon from "../ui/AppIcon.vue";
import BaseModal from "../ui/BaseModal.vue";
import Spinner from "../ui/Spinner.vue";
import FilePreviewPane from "./FilePreviewPane.vue";
import ReasoningEntry from "./ReasoningEntry.vue";
import AvatarCropModal from "../settings/AvatarCropModal.vue";

const IMAGE_EXTS = new Set([".png", ".jpg", ".jpeg", ".webp", ".gif"]);

const props = defineProps<{
  mode?: "main" | "side";
  assistantName?: string;
  assistantAvatarUrl?: string | null;
  plan: Plan | null;
  reasoning: ReasoningBlock[];
  citations?: CitationItem[];
  streaming: boolean;
  currentStep: { index: number; total: number; title: string } | null;
  runningTool: string | null;
  turnKey: string;
  activeTab?: TaskPanelTab;
  fileScope?: "all" | "conversation";
  files: ConversationFile[];
  uploads: UploadTask[];
  filesLoading?: boolean;
  uploadDisabled?: boolean;
  hideHeader?: boolean;
  previewTarget?: PreviewTarget | null;
  resizing?: boolean;
  deletingFileId?: string | null;
  downloadingFileId?: string | null;
  attachLibraryAction?: (fileIds: string[]) => Promise<void>;
}>();

const emit = defineEmits<{
  "update:activeTab": [TaskPanelTab];
  "update:fileScope": ["all" | "conversation"];
  upload: [files: FileList, dataTransfer?: DataTransfer | null];
  "cancel-upload": [localId: string];
  "dismiss-upload": [localId: string];
  "retry-upload": [localId: string];
  "delete-file": [fileId: string];
  "download-file": [file: ConversationFile];
  "preview-file": [file: ConversationFile];
  "open-deliverable": [target: DeliverableTarget];
  "open-citation": [citation: CitationItem];
  "open-lightbox": [file: ConversationFile, siblings: ConversationFile[]];
  "insert-file": [file: ConversationFile];
  "locate-file-message": [file: ConversationFile];
  "rename-file": [fileId: string, filename: string];
  "create-file": [filename: string, content: string];
  "close-preview": [];
  "attach-library": [fileIds: string[]];
}>();

const isMainMode = computed(() => props.mode === "main");
const resolvedAssistantName = computed(() => props.assistantName?.trim() || "Whitz");
const assistantAvatarFailed = ref(false);
watch(
  () => props.assistantAvatarUrl,
  () => {
    assistantAvatarFailed.value = false;
  },
);

const filesStore = useFilesStore();
const auth = useAuthStore();

// 头像 / 昵称快捷编辑（第一行头像、第二行昵称）
const avatarPickerInput = ref<HTMLInputElement | null>(null);
const avatarCropOpen = ref(false);
const pendingAvatarFile = ref<File | null>(null);
const headerError = ref<string | null>(null);
const renaming = ref(false);
const renameDraft = ref("");
const renameSaving = ref(false);
const renameInput = ref<HTMLInputElement | null>(null);

function pickAssistantAvatar() {
  headerError.value = null;
  avatarPickerInput.value?.click();
}

function onAssistantAvatarChange(e: Event) {
  const input = e.target as HTMLInputElement;
  const file = input.files?.[0] ?? null;
  input.value = "";
  headerError.value = null;
  if (!file) return;
  if (!["image/png", "image/jpeg", "image/webp"].includes(file.type)) {
    headerError.value = "请选择 PNG、JPEG 或 WebP 格式的图片";
    return;
  }
  pendingAvatarFile.value = file;
  avatarCropOpen.value = true;
}

function startRename() {
  headerError.value = null;
  renameDraft.value = resolvedAssistantName.value;
  renaming.value = true;
  void nextTick(() => {
    renameInput.value?.focus();
    renameInput.value?.select();
  });
}

function cancelRename() {
  renaming.value = false;
  renameDraft.value = "";
}

async function submitRename() {
  if (!renaming.value || renameSaving.value) return;
  const next = renameDraft.value.trim() || "Whitz";
  if (next === resolvedAssistantName.value) {
    cancelRename();
    return;
  }
  renameSaving.value = true;
  headerError.value = null;
  try {
    await api.patch("/users/me/assistant", { assistant_name: next });
    await auth.refreshUser();
    renaming.value = false;
    renameDraft.value = "";
  } catch (e: any) {
    headerError.value = typeof e?.detail?.detail === "string" ? e.detail.detail : (e?.message ?? "昵称修改失败");
  } finally {
    renameSaving.value = false;
  }
}

const fileInput = ref<HTMLInputElement | null>(null);
const splitContainerRef = ref<HTMLElement | null>(null);
const stepsRatio = ref(56);
const draggingSplit = ref(false);
let splitStartY = 0;
let splitStartRatio = 56;

function onSplitPointerDown(e: PointerEvent) {
  const container = splitContainerRef.value;
  if (!container) return;
  const target = e.currentTarget as HTMLElement;
  target.setPointerCapture(e.pointerId);
  draggingSplit.value = true;
  splitStartY = e.clientY;
  splitStartRatio = stepsRatio.value;
}

function onSplitPointerMove(e: PointerEvent) {
  if (!draggingSplit.value || !splitContainerRef.value) return;
  const totalH = splitContainerRef.value.clientHeight;
  if (totalH <= 0) return;
  const deltaPct = ((e.clientY - splitStartY) / totalH) * 100;
  stepsRatio.value = Math.round(Math.max(20, Math.min(80, splitStartRatio + deltaPct)) * 10) / 10;
}

function onSplitPointerUp(e: PointerEvent) {
  if (!draggingSplit.value) return;
  draggingSplit.value = false;
  const target = e.currentTarget as HTMLElement;
  if (target.hasPointerCapture(e.pointerId)) {
    target.releasePointerCapture(e.pointerId);
  }
}

function onSplitKeydown(e: KeyboardEvent) {
  if (e.key === "ArrowUp") {
    e.preventDefault();
    stepsRatio.value = Math.max(20, stepsRatio.value - 5);
  } else if (e.key === "ArrowDown") {
    e.preventDefault();
    stepsRatio.value = Math.min(80, stepsRatio.value + 5);
  }
}

const dragDepth = ref(0);
const dragValid = ref(true);
const dragReason = ref("");
const isDragging = computed(() => dragDepth.value > 0);

function openFilePicker() {
  if (props.uploadDisabled) return;
  fileInput.value?.click();
}

function onFileChange(e: Event) {
  const input = e.target as HTMLInputElement;
  if (input.files && input.files.length > 0) {
    emit("upload", input.files, null);
  }
  input.value = "";
}

function onDragEnter(e: DragEvent) {
  const check = validateDragItems(e.dataTransfer);
  if (!check.hasFiles) return;
  e.preventDefault();
  dragDepth.value += 1;
  dragValid.value = check.valid;
  dragReason.value = check.reason ?? "";
}

function onDragOver(e: DragEvent) {
  const check = validateDragItems(e.dataTransfer);
  if (!check.hasFiles) return;
  e.preventDefault();
  dragValid.value = check.valid;
  dragReason.value = check.reason ?? "";
  if (e.dataTransfer) {
    e.dataTransfer.dropEffect = check.valid && !props.uploadDisabled ? "copy" : "none";
  }
}

function onDragLeave(e: DragEvent) {
  if (dragDepth.value <= 0) return;
  const check = validateDragItems(e.dataTransfer);
  if (!check.hasFiles && dragDepth.value === 0) return;
  dragDepth.value = Math.max(0, dragDepth.value - 1);
  if (dragDepth.value === 0) {
    dragValid.value = true;
    dragReason.value = "";
  }
}

function onDrop(e: DragEvent) {
  const hadFiles = e.dataTransfer?.types?.includes("Files") || (e.dataTransfer?.files?.length ?? 0) > 0;
  dragDepth.value = 0;
  dragValid.value = true;
  dragReason.value = "";
  if (!hadFiles) return;
  e.preventDefault();
  if (props.uploadDisabled) return;
  if (e.dataTransfer?.files && e.dataTransfer.files.length > 0) {
    emit("upload", e.dataTransfer.files, e.dataTransfer);
  }
}

function onDeleteClick(fileId: string) {
  if (props.deletingFileId === fileId) return;
  emit("delete-file", fileId);
}

function onDownloadClick(file: ConversationFile) {
  if (props.downloadingFileId === file.id) return;
  emit("download-file", file);
}

const items = computed<PlanItem[]>(() => props.plan?.items ?? []);

function blocksFor(item: PlanItem, index: number): ReasoningBlock[] {
  return props.reasoning.filter((b) => {
    if (b.step == null) return false;
    if (b.step_id != null && item.id != null) return b.step_id === String(item.id);
    return b.step === index;
  });
}

const steps = computed(() =>
  items.value.map((item, idx) => ({
    item,
    index: idx + 1,
    blocks: blocksFor(item, idx + 1),
  })),
);

const toggledSteps = ref<Record<string, boolean>>({});

function stepKey(step: { item: PlanItem; index: number }): string {
  return step.item.id != null ? String(step.item.id) : `idx-${step.index}`;
}

function stepOpen(step: { item: PlanItem; index: number }): boolean {
  return toggledSteps.value[stepKey(step)] ?? step.item.status === "in_progress";
}

function toggleStep(step: { item: PlanItem; index: number }) {
  toggledSteps.value = { ...toggledSteps.value, [stepKey(step)]: !stepOpen(step) };
}

function stepMeta(step: { blocks: ReasoningBlock[] }): string {
  const calls = step.blocks.length;
  const tools = step.blocks.reduce((sum, b) => sum + (b.tools?.length ?? 0), 0);
  return [calls ? `${calls} 段思考` : "", tools ? `${tools} 个操作` : ""].filter(Boolean).join(" · ");
}

watch(
  () => props.streaming,
  (val, old) => {
    if (val && !old) toggledSteps.value = {};
  },
);

watch(
  () => props.turnKey,
  async () => {
    toggledSteps.value = {};
    await nextTick();
    if (scrollEl.value) scrollEl.value.scrollTop = 0;
  },
);

const matchedBlocks = computed(() => new Set(steps.value.flatMap((s) => s.blocks)));
const planningBlocks = computed(() => props.reasoning.filter((b) => b.step == null && b.title !== "总结"));
const summaryBlocks = computed(() => props.reasoning.filter((b) => b.step == null && b.title === "总结"));
const looseBlocks = computed(() =>
  items.value.length
    ? props.reasoning.filter((b) => b.step != null && !matchedBlocks.value.has(b))
    : props.reasoning,
);

const citationsList = computed<CitationItem[]>(() =>
  (props.citations ?? []).filter((item) => !isMemoryCitation(item)),
);

const citationSummaryText = computed(() => {
  const list = citationsList.value;
  if (!list.length) return "";
  let chatCount = 0;
  const seenFiles = new Set<string>();
  for (const item of list) {
    if (item.source_type === "file") {
      seenFiles.add(item.source_id || item.title);
    } else {
      chatCount++;
    }
  }
  const fileCount = seenFiles.size;
  const parts: string[] = [];
  if (fileCount) parts.push(`${fileCount} 份文档`);
  if (chatCount) parts.push(`${chatCount} 段历史对话`);
  return parts.length ? `参考了 ${parts.join(" · ")}` : `参考了 ${list.length} 条知识来源`;
});

function citationTypeLabel(sourceType: string): string {
  if (sourceType === "file") return "文档";
  if (sourceType === "chat_digest") return "对话摘要";
  return "历史对话";
}

function citationConfidenceClass(confidence?: string): string {
  if (confidence === "high") return "bg-success";
  if (confidence === "low") return "bg-fg-faint";
  return "bg-accent";
}

const done = computed(() => items.value.filter((i) => i.status === "completed").length);
const pct = computed(() => (items.value.length ? Math.round((done.value / items.value.length) * 100) : 0));
const hasContent = computed(() => items.value.length > 0 || props.reasoning.length > 0 || citationsList.value.length > 0);

const statusOf = (status: string) =>
  status === "completed" ? "已完成" : status === "in_progress" ? "进行中" : "待执行";

const scrollEl = ref<HTMLElement | null>(null);
const signature = computed(
  () =>
    props.reasoning
      .map((b) => `${b.text.length}:${b.tools?.length ?? 0}:${(b.tools ?? []).map((t) => t.args?.length ?? 0).join(",")}`)
      .join("|") +
    `:${props.streaming}:${items.value.map((i) => i.status).join("")}`,
);

watch(
  signature,
  async () => {
    const el = scrollEl.value;
    if (!el) return;
    const follow = el.scrollHeight - el.scrollTop - el.clientHeight < 120;
    await nextTick();
    if (follow) el.scrollTop = el.scrollHeight;
  },
  { flush: "post" },
);

const totalFileCount = computed(() => props.files.length + props.uploads.filter((u) => u.status !== "error").length);

const failedThumbIds = ref<Set<string>>(new Set());
const refreshedThumbIds = new Set<string>();

function isImageFile(file: { category: string; ext?: string }): boolean {
  return file.category === "image" || IMAGE_EXTS.has((file.ext || "").toLowerCase());
}

function fileThumbUrl(file: ConversationFile): string | null {
  if (!isImageFile(file) || failedThumbIds.value.has(file.id)) return null;
  return file.thumb_url || file.preview_url || null;
}

async function onThumbError(file: ConversationFile) {
  if (!refreshedThumbIds.has(file.id)) {
    refreshedThumbIds.add(file.id);
    try {
      const fresh = await filesStore.ensureFreshUrl(file, true);
      if (fresh) return;
    } catch {
      /* fall back below */
    }
  }
  const next = new Set(failedThumbIds.value);
  next.add(file.id);
  failedThumbIds.value = next;
}

// Library quick picker modal
const libraryOpen = ref(false);
const libraryLoading = ref(false);
const libraryAttaching = ref(false);
const libraryError = ref<string | null>(null);
const libraryQuery = ref("");
const libraryItems = ref<LibraryFileItem[]>([]);
const selectedLibraryIds = ref<Set<string>>(new Set());

const existingFileIds = computed(() => new Set(props.files.map((f) => f.id)));

const filteredLibraryItems = computed(() => {
  const q = libraryQuery.value.trim().toLowerCase();
  return libraryItems.value.filter((item) => {
    if (!q) return true;
    return (
      item.filename.toLowerCase().includes(q) ||
      (item.conversation_title ?? "").toLowerCase().includes(q)
    );
  });
});

async function openLibraryPicker() {
  if (props.uploadDisabled) return;
  libraryOpen.value = true;
  libraryError.value = null;
  selectedLibraryIds.value = new Set();
  libraryLoading.value = true;
  try {
    libraryItems.value = await filesStore.fetchLibraryFiles({ page: 1, page_size: 60 });
  } catch (e: any) {
    libraryError.value = e?.detail?.detail ?? e?.message ?? "加载个人资料库失败";
  } finally {
    libraryLoading.value = false;
  }
}

function toggleLibrarySelect(id: string) {
  if (existingFileIds.value.has(id)) return;
  const next = new Set(selectedLibraryIds.value);
  if (next.has(id)) next.delete(id);
  else next.add(id);
  selectedLibraryIds.value = next;
}

async function confirmLibraryAttach() {
  if (libraryAttaching.value) return;
  const ids = [...selectedLibraryIds.value];
  if (!ids.length) return;
  libraryAttaching.value = true;
  libraryError.value = null;
  try {
    if (props.attachLibraryAction) {
      await props.attachLibraryAction(ids);
    } else {
      emit("attach-library", ids);
    }
    libraryOpen.value = false;
  } catch (e: any) {
    libraryError.value = e?.detail?.detail ?? e?.message ?? "引用资料库文件失败";
  } finally {
    libraryAttaching.value = false;
  }
}

// Grouped files (Main Chat "all" mode groups by conversation newest-first; otherwise single group)
interface FileDisplayGroup {
  key: string;
  title: string | null;
  images: ConversationFile[];
  others: ConversationFile[];
}

const allImageFiles = computed(() => props.files.filter((f) => isImageFile(f)));

const groupedFiles = computed<FileDisplayGroup[]>(() => {
  const showConvHeaders = isMainMode.value && (props.fileScope ?? "all") === "all";
  if (!showConvHeaders) {
    const images: ConversationFile[] = [];
    const others: ConversationFile[] = [];
    for (const f of props.files) {
      if (isImageFile(f)) images.push(f);
      else others.push(f);
    }
    return props.files.length ? [{ key: "current", title: null, images, others }] : [];
  }

  const order: string[] = [];
  const map = new Map<string, FileDisplayGroup>();
  for (const f of props.files) {
    const gKey = f.conversation_id ?? "__library__";
    let g = map.get(gKey);
    if (!g) {
      g = {
        key: gKey,
        title: f.conversation_title || (f.conversation_id ? "对话工作区" : "个人资料库"),
        images: [],
        others: [],
      };
      map.set(gKey, g);
      order.push(gKey);
    }
    if (isImageFile(f)) g.images.push(f);
    else g.others.push(f);
  }
  return order.map((k) => map.get(k)!);
});

function onImageTileClick(file: ConversationFile) {
  emit("open-lightbox", file, allImageFiles.value.length ? allImageFiles.value : [file]);
}

// Inline rename state
const renamingFileId = ref<string | null>(null);
const renameFileDraft = ref("");

function startFileRename(file: ConversationFile) {
  renamingFileId.value = file.id;
  renameFileDraft.value = file.filename;
}

function cancelFileRename() {
  renamingFileId.value = null;
  renameFileDraft.value = "";
}

function submitFileRename(file: ConversationFile) {
  const next = renameFileDraft.value.trim();
  renamingFileId.value = null;
  renameFileDraft.value = "";
  if (!next || next === file.filename) return;
  emit("rename-file", file.id, next);
}

// Create new text file modal state
const createModalOpen = ref(false);
const createFilename = ref("");
const createContent = ref("");
const createError = ref<string | null>(null);
const QUICK_CREATE_EXTS = [".md", ".txt", ".csv", ".html", ".json", ".py"];

function openCreateFileModal() {
  if (props.uploadDisabled) return;
  createFilename.value = "note.md";
  createContent.value = "";
  createError.value = null;
  createModalOpen.value = true;
}

function applyQuickExt(ext: string) {
  const cur = createFilename.value.trim();
  const base = cur ? cur.replace(/\.[^.]+$/, "") : "untitled";
  createFilename.value = `${base}${ext}`;
}

function submitCreateFile() {
  const fname = createFilename.value.trim();
  if (!fname) {
    createError.value = "请输入文件名";
    return;
  }
  createError.value = null;
  createModalOpen.value = false;
  emit("create-file", fname, createContent.value);
}
</script>

<template>
  <div
    class="relative flex h-full flex-col"
    @dragenter="onDragEnter"
    @dragover="onDragOver"
    @dragleave="onDragLeave"
    @drop="onDrop"
  >
    <input
      ref="fileInput"
      type="file"
      multiple
      :accept="ACCEPT_ATTR"
      class="sr-only"
      @change="onFileChange"
    />

    <!-- File Preview Mode (hides both Steps & Files list panes) -->
    <FilePreviewPane
      v-if="previewTarget"
      :target="previewTarget"
      :hide-header="hideHeader"
      :resizing="resizing"
      @close="emit('close-preview')"
      @download="emit('download-file', $event)"
      @open-deliverable="emit('open-deliverable', $event)"
    />

    <template v-else>
      <!-- Main Chat Right-Side Header: 头像居中一行、昵称居中一行（分别点击编辑） -->
      <div v-if="isMainMode" class="shrink-0 px-4 pb-4" :class="hideHeader ? 'pt-3' : 'pt-16'">
        <input
          ref="avatarPickerInput"
          type="file"
          accept="image/png,image/jpeg,image/webp"
          class="sr-only"
          @change="onAssistantAvatarChange"
        />

        <div class="flex flex-col items-center">
          <!-- 第一行：助手头像（点击更换） -->
          <button
            type="button"
            class="focus-ring group relative flex h-[88px] w-[88px] shrink-0 items-center justify-center overflow-hidden rounded-full bg-surface ring-1 ring-line transition-shadow hover:ring-2 hover:ring-accent/60"
            title="点击更换助手头像"
            aria-label="更换助手头像"
            @click="pickAssistantAvatar"
          >
            <img
              v-if="assistantAvatarUrl && !assistantAvatarFailed"
              :src="assistantAvatarUrl"
              :alt="resolvedAssistantName"
              class="h-full w-full object-cover"
              @error="assistantAvatarFailed = true"
            />
            <span v-else class="brand-mark-tight h-[28px] w-[44px] text-fg" aria-hidden="true" />
            <span
              class="pointer-events-none absolute inset-0 flex items-center justify-center bg-black/45 text-white opacity-0 transition-opacity duration-150 group-hover:opacity-100 group-focus-visible:opacity-100"
              aria-hidden="true"
            >
              <AppIcon name="camera" class="h-6 w-6 scale-90 transition-transform duration-200 group-hover:scale-100" :stroke-width="1.8" />
            </span>
          </button>

          <!-- 第二行：助手昵称（点击修改） -->
          <form v-if="renaming" class="mt-2.5 flex items-center justify-center gap-1" @submit.prevent="submitRename">
            <span class="h-6 w-6 shrink-0" aria-hidden="true" />
            <input
              ref="renameInput"
              v-model="renameDraft"
              type="text"
              maxlength="80"
              :disabled="renameSaving"
              aria-label="助手昵称"
              class="w-[156px] rounded-full border border-line bg-canvas px-3 py-1 text-center text-[15px] font-semibold text-fg outline-none transition-colors focus:border-accent disabled:opacity-60"
              @blur="submitRename"
              @keydown.esc.prevent="cancelRename"
            />
            <button
              type="button"
              class="focus-ring flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-fg-muted transition-colors hover:bg-hover hover:text-fg"
              title="取消修改"
              aria-label="取消修改昵称"
              @mousedown.prevent
              @click="cancelRename"
            >
              <AppIcon name="close" class="h-3.5 w-3.5" :stroke-width="2" />
            </button>
          </form>
          <button
            v-else
            type="button"
            class="focus-ring group relative mt-2.5 flex w-full items-center justify-center rounded-full px-8 py-1 text-[15px] font-semibold text-fg transition-colors hover:bg-hover"
            title="点击修改助手昵称"
            aria-label="修改助手昵称"
            @click="startRename"
          >
            <span class="max-w-full truncate text-center">{{ resolvedAssistantName }}</span>
            <AppIcon
              name="edit"
              class="absolute right-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-fg-faint opacity-0 transition-opacity group-hover:opacity-100"
              :stroke-width="1.9"
            />
          </button>

          <p v-if="headerError" role="alert" class="mt-1.5 max-w-full text-center text-[11.5px] leading-snug text-danger">
            {{ headerError }}
          </p>
        </div>
      </div>

      <!-- Side Chat Desktop Header (hidden on mobile where drawer provides top header) -->
      <div v-else-if="!hideHeader" class="shrink-0 px-5 pb-2 pt-3.5 lg:pr-14">
        <div class="flex h-10 items-center justify-between">
          <h3 class="text-[16px] font-semibold text-fg">任务面板</h3>
        </div>
      </div>

      <!-- Split-pane container: Steps + Handle + Files (both Main Chat and Side Chat) -->
    <div ref="splitContainerRef" class="flex min-h-0 flex-1 flex-col">
      <!-- Top Pane: Steps -->
      <section
        aria-label="步骤"
        class="flex min-h-0 flex-col overflow-hidden"
        :style="{ flexBasis: `${stepsRatio}%`, flexGrow: 0, flexShrink: 0 }"
      >
        <div class="flex shrink-0 items-center justify-between px-4 pb-1.5 pt-2">
          <div class="flex items-center gap-1.5">
            <span class="text-[13px] font-semibold text-fg">步骤</span>
            <span v-if="items.length" class="text-[11.5px] tabular-nums text-fg-faint">{{ done }}/{{ items.length }}</span>
          </div>
          <span v-if="runningTool && streaming" class="max-w-[170px] truncate text-[11.5px] text-fg-muted">
            调用 {{ runningTool }}
          </span>
        </div>

        <div ref="scrollEl" v-scrollbar class="custom-scrollbar min-h-0 flex-1 overflow-y-auto pl-4 pr-1.5 pb-3 pt-1">
          <section v-if="items.length && planningBlocks.length" class="mb-4">
            <h4 class="mb-2 text-[13.5px] font-medium text-fg-muted">规划</h4>
            <div class="space-y-3">
              <div v-for="(block, bi) in planningBlocks" :key="bi">
                <ReasoningEntry :block="block" />
              </div>
            </div>
          </section>

          <section v-if="steps.length" class="mb-4">
            <div class="mb-2 flex items-center justify-between">
              <h4 class="text-[13.5px] font-medium text-fg-muted">执行步骤</h4>
            </div>
            <div class="mb-3 h-1 overflow-hidden rounded-full bg-surface">
              <div class="h-full rounded-full bg-accent transition-all duration-500" :style="{ width: pct + '%' }" />
            </div>
            <div class="space-y-2">
              <details
                v-for="step in steps"
                :key="stepKey(step)"
                :open="stepOpen(step) && step.blocks.length > 0"
                class="disclosure-card overflow-hidden rounded-xl bg-canvas/75"
              >
                <summary
                  class="focus-ring flex w-full items-start gap-2 px-3 py-2.5 text-left"
                  :class="step.blocks.length ? 'cursor-pointer' : 'cursor-default'"
                  @click.prevent="toggleStep(step)"
                >
                  <span class="mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center">
                    <span v-if="step.item.status === 'in_progress'" class="text-accent"><Spinner :size="14" /></span>
                    <span
                      v-else-if="step.item.status === 'completed'"
                      class="flex h-4 w-4 items-center justify-center rounded-full bg-success-weak text-success"
                    >
                      <AppIcon name="check" motion="check-draw" class="h-2.5 w-2.5" :stroke-width="2.8" />
                    </span>
                    <span v-else class="h-3 w-3 rounded-full border-[1.5px] border-line-strong" />
                  </span>
                  <div class="min-w-0 flex-1">
                    <div class="flex items-center gap-1.5">
                      <span class="shrink-0 text-[11.5px] font-medium tabular-nums text-fg-faint">步骤 {{ step.index }}</span>
                      <span
                        class="truncate text-[14px] leading-snug"
                        :class="
                          step.item.status === 'completed'
                            ? 'text-fg-faint'
                            : step.item.status === 'in_progress'
                              ? 'font-medium text-fg'
                              : 'text-fg-muted'
                        "
                      >
                        {{ step.item.content }}
                      </span>
                    </div>
                    <span class="mt-0.5 flex items-center gap-1 text-[12px] text-fg-faint">
                      {{ statusOf(step.item.status) }}
                      <template v-if="!stepOpen(step) && stepMeta(step)"> · {{ stepMeta(step) }}</template>
                    </span>
                  </div>
                  <AppIcon
                    v-if="step.blocks.length"
                    name="chevron-right"
                    motion="chevron-r"
                    class="mt-1 h-3.5 w-3.5 shrink-0 text-fg-faint"
                    :stroke-width="2"
                  />
                </summary>

                <div v-if="step.blocks.length" class="space-y-2 px-3 pb-2.5 pt-0.5">
                  <ReasoningEntry v-for="(block, bi) in step.blocks" :key="bi" :block="block" />
                </div>
              </details>
            </div>
          </section>

          <section v-if="items.length && summaryBlocks.length" class="mb-4">
            <h4 class="mb-2 text-[13.5px] font-medium text-fg-muted">总结</h4>
            <div class="space-y-2">
              <ReasoningEntry v-for="(block, bi) in summaryBlocks" :key="bi" :block="block" />
            </div>
          </section>

          <section v-if="looseBlocks.length" class="mb-4">
            <h4 class="mb-2 text-[13.5px] font-medium text-fg-muted">
              {{ items.length ? "其他记录" : "思考与执行" }}
            </h4>
            <div class="space-y-3">
              <div v-for="(block, bi) in looseBlocks" :key="bi">
                <ReasoningEntry :block="block" />
              </div>
            </div>
          </section>

          <section v-if="citationsList.length" class="mb-4">
            <details
              open
              class="whitz-citations-disclosure rounded-xl border border-line/80 bg-canvas/75 px-3 py-2 text-[12.5px]"
            >
              <summary class="focus-ring flex items-center gap-2 rounded-lg py-0.5 text-fg-muted select-none hover:text-fg">
                <AppIcon name="chevron-right" motion="none" class="whitz-cite-chevron h-3.5 w-3.5 shrink-0 text-fg-faint" :stroke-width="2.2" />
                <AppIcon name="book" motion="pop" class="h-3.5 w-3.5 shrink-0 text-accent" :stroke-width="1.95" />
                <span class="min-w-0 flex-1 truncate font-medium text-fg">{{ citationSummaryText }}</span>
                <span class="rounded-full bg-surface px-1.5 py-0.5 text-[10.5px] tabular-nums text-fg-faint">
                  {{ citationsList.length }}
                </span>
              </summary>

              <div class="mt-2.5 grid grid-cols-1 gap-2">
                <button
                  v-for="item in citationsList"
                  :key="item.citation_id"
                  type="button"
                  class="focus-ring flex flex-col gap-1 rounded-xl border border-line/70 bg-sidebar/70 p-2.5 text-left transition-colors hover:border-line-strong hover:bg-canvas"
                  @click="emit('open-citation', item)"
                >
                  <div class="flex items-center gap-1.5">
                    <span class="inline-flex h-4.5 min-w-5 items-center justify-center rounded-full bg-accent-weak px-1.5 text-[10.5px] font-semibold text-accent">
                      {{ item.citation_id }}
                    </span>
                    <span class="rounded bg-surface px-1.5 py-0.5 text-[10.5px] font-medium text-fg-muted">
                      {{ citationTypeLabel(item.source_type) }}
                    </span>
                    <span class="min-w-0 flex-1 truncate text-[12.5px] font-medium text-fg" :title="item.title">
                      {{ item.title }}
                    </span>
                    <span
                      class="h-1.5 w-1.5 shrink-0 rounded-full"
                      :class="citationConfidenceClass(item.confidence)"
                      :title="`置信度：${item.confidence || 'medium'}`"
                    />
                  </div>
                  <p v-if="item.subtitle" class="truncate text-[11px] text-fg-faint" :title="item.subtitle">
                    {{ item.subtitle }}
                  </p>
                  <p class="line-clamp-2 text-[11.5px] leading-relaxed text-fg-muted">
                    {{ item.snippet }}
                  </p>
                </button>
              </div>
            </details>
          </section>

          <div v-if="runningTool && streaming" class="mt-1 flex items-center gap-2 rounded-lg bg-surface px-3 py-2 text-[12.5px] text-fg-muted">
            <Spinner :size="13" class="shrink-0 text-accent" />
            <span class="truncate">正在调用 <span class="font-medium text-fg">{{ runningTool }}</span></span>
          </div>

          <div
            v-if="streaming && !hasContent && !currentStep && !runningTool"
            class="flex min-h-full flex-col items-center justify-center gap-2.5 px-4 text-center"
          >
            <Spinner :size="18" class="text-accent" />
            <p class="text-[13px] leading-relaxed text-fg-muted">
              正在连接助理并分析任务…
            </p>
          </div>

          <div v-else-if="!hasContent && !currentStep" class="flex min-h-full items-center justify-center px-4 text-center">
            <p class="text-[13px] leading-relaxed text-fg-faint">
              暂无运行详情。<br />助理处理多步骤任务或读取文件时，这里会按步骤显示思考与工具调用。
            </p>
          </div>
        </div>
      </section>

      <!-- Draggable Split Handle -->
      <div
        role="separator"
        tabindex="0"
        aria-orientation="horizontal"
        aria-label="调整步骤与文件区域高度比例"
        aria-valuemin="20"
        aria-valuemax="80"
        :aria-valuenow="Math.round(stepsRatio)"
        title="上下拖拽调整区域高度"
        class="focus-ring group relative flex h-4 shrink-0 cursor-row-resize touch-none select-none items-center justify-center bg-sidebar transition-colors hover:bg-hover/60"
        :class="draggingSplit ? 'bg-hover/80' : ''"
        @pointerdown="onSplitPointerDown"
        @pointermove="onSplitPointerMove"
        @pointerup="onSplitPointerUp"
        @pointercancel="onSplitPointerUp"
        @keydown="onSplitKeydown"
      >
        <span
          class="h-1 w-9 rounded-full transition-colors"
          :class="draggingSplit ? 'bg-fg-muted' : 'bg-line-strong group-hover:bg-fg-faint'"
          aria-hidden="true"
        />
      </div>

      <!-- Bottom Pane: Files (Both Main Chat & Side Chat, newest first) -->
      <section aria-label="文件" class="flex min-h-0 flex-1 flex-col overflow-hidden">
        <div class="flex shrink-0 flex-wrap items-center justify-between gap-1.5 px-4 pb-2 pt-2">
          <div class="flex items-center gap-1.5">
            <span class="text-[13px] font-semibold text-fg">文件</span>
            <span class="rounded-full bg-surface px-1.5 py-0.5 text-[11px] tabular-nums text-fg-muted">
              <template v-if="isMainMode && (fileScope ?? 'all') === 'all'">{{ totalFileCount }}</template>
              <template v-else>{{ totalFileCount }} / {{ MAX_FILES_PER_CONVERSATION }}</template>
            </span>
            <!-- Main Chat Scope Switcher -->
            <div v-if="isMainMode" class="ml-1 inline-flex rounded-lg bg-surface p-0.5 text-[11px]">
              <button
                type="button"
                class="focus-ring rounded-md px-1.5 py-0.5 font-medium transition-colors"
                :class="(fileScope ?? 'all') === 'all' ? 'bg-canvas text-fg shadow-2xs' : 'text-fg-muted hover:text-fg'"
                @click="emit('update:fileScope', 'all')"
              >
                全部
              </button>
              <button
                type="button"
                class="focus-ring rounded-md px-1.5 py-0.5 font-medium transition-colors"
                :class="fileScope === 'conversation' ? 'bg-canvas text-fg shadow-2xs' : 'text-fg-muted hover:text-fg'"
                @click="emit('update:fileScope', 'conversation')"
              >
                主聊
              </button>
            </div>
          </div>
          <div class="flex items-center gap-1">
            <button
              type="button"
              class="focus-ring inline-flex items-center gap-1 rounded-lg bg-canvas px-2 py-1 text-[11.5px] font-medium text-fg-muted transition-colors hover:bg-hover hover:text-fg disabled:cursor-not-allowed disabled:opacity-50"
              :disabled="uploadDisabled"
              title="新建文本/代码/CSV/HTML 文件"
              @click="openCreateFileModal"
            >
              <span>新建</span>
            </button>
            <button
              type="button"
              class="focus-ring inline-flex items-center gap-1 rounded-lg bg-canvas px-2 py-1 text-[11.5px] font-medium text-fg-muted transition-colors hover:bg-hover hover:text-fg disabled:cursor-not-allowed disabled:opacity-50"
              :disabled="uploadDisabled"
              title="从个人资料库引用文件"
              @click="openLibraryPicker"
            >
              <span>资料库</span>
            </button>
            <button
              type="button"
              class="focus-ring inline-flex items-center gap-1 rounded-lg bg-canvas px-2 py-1 text-[11.5px] font-medium text-fg transition-colors hover:bg-hover disabled:cursor-not-allowed disabled:opacity-50"
              :disabled="uploadDisabled"
              @click="openFilePicker"
            >
              <AppIcon name="plus" class="h-3.5 w-3.5" :stroke-width="2.1" />
              <span>上传</span>
            </button>
          </div>
        </div>

        <div v-scrollbar class="custom-scrollbar flex min-h-0 flex-1 flex-col overflow-y-auto pl-4 pr-2.5 pb-4 pt-1">
          <!-- Active upload queue -->
          <div v-if="uploads.length" class="mb-3 space-y-2">
            <div
              v-for="u in uploads"
              :key="u.localId"
              class="rounded-xl p-2.5 text-[12.5px]"
              :class="u.status === 'error' ? 'bg-danger-weak text-danger' : 'bg-canvas/85 text-fg'"
            >
              <div class="flex items-center gap-2">
                <img
                  v-if="u.localPreviewUrl"
                  :src="u.localPreviewUrl"
                  :alt="u.filename"
                  class="h-9 w-9 shrink-0 rounded-lg bg-surface object-cover"
                />
                <span v-else class="shrink-0 rounded bg-surface px-1.5 py-0.5 text-[10.5px] font-medium text-fg-muted">
                  {{ categoryLabel(u.category, u.ext) }}
                </span>
                <span class="min-w-0 flex-1 truncate font-medium" :title="u.filename">{{ u.filename }}</span>
                <span class="shrink-0 inline-flex items-center gap-1 tabular-nums text-[11.5px] text-fg-faint">
                  <Spinner v-if="u.status === 'signing' || u.status === 'completing'" :size="11" />
                  {{ u.status === "signing" ? "签名中" : u.status === "uploading" ? `${u.progress}%` : u.status === "completing" ? "校验中" : "失败" }}
                </span>
                <button
                  v-if="u.status === 'error'"
                  type="button"
                  class="focus-ring shrink-0 rounded-md px-1.5 py-0.5 text-[11px] font-medium text-danger transition-colors hover:bg-danger/15"
                  aria-label="重试上传"
                  @click="emit('retry-upload', u.localId)"
                >
                  重试
                </button>
                <button
                  type="button"
                  class="focus-ring flex h-6 w-6 shrink-0 items-center justify-center rounded-md text-fg-faint transition-colors hover:bg-hover hover:text-fg"
                  :aria-label="u.status === 'error' ? '关闭错误项' : '取消上传'"
                  @click="u.status === 'error' ? emit('dismiss-upload', u.localId) : emit('cancel-upload', u.localId)"
                >
                  <AppIcon name="close" class="h-3.5 w-3.5" :stroke-width="2" />
                </button>
              </div>
              <progress
                v-if="u.status !== 'error'"
                class="upload-progress mt-2 h-1 w-full"
                :value="u.status === 'uploading' ? u.progress : undefined"
                max="100"
                :aria-label="`${u.filename} 上传进度`"
              />
              <p v-if="u.status === 'error' && u.error" class="mt-1 text-[11.5px]">{{ u.error }}</p>
            </div>
          </div>

          <!-- Ready workspace files -->
          <div v-if="filesLoading && !files.length" class="flex flex-1 items-center justify-center py-6 text-[13px] text-fg-faint">
            正在加载工作区文件…
          </div>

          <div v-else-if="groupedFiles.length" class="space-y-3.5">
            <div v-for="group in groupedFiles" :key="group.key" class="space-y-2">
              <div
                v-if="group.title"
                class="flex items-center gap-1.5 pt-0.5 text-[11.5px] font-medium text-fg-faint"
              >
                <span class="truncate">{{ group.title }}</span>
                <span class="h-px flex-1 bg-line/70" aria-hidden="true" />
              </div>

              <!-- Pure Image Grid (images show ONLY the image, no filename/size clutter) -->
              <div v-if="group.images.length" class="grid grid-cols-3 gap-2">
                <div
                  v-for="img in group.images"
                  :key="img.id"
                  role="button"
                  tabindex="0"
                  class="focus-ring group/img relative aspect-square cursor-pointer overflow-hidden rounded-xl bg-canvas"
                  :title="img.qa_snippet ? `${img.filename} · ${img.qa_snippet}` : img.filename"
                  @click="onImageTileClick(img)"
                  @keydown.enter.self="onImageTileClick(img)"
                  @keydown.space.self.prevent="onImageTileClick(img)"
                >
                  <img
                    v-if="fileThumbUrl(img)"
                    :src="fileThumbUrl(img)!"
                    :alt="img.filename"
                    class="h-full w-full object-cover transition-transform duration-200 group-hover/img:scale-[1.04]"
                    @error="onThumbError(img)"
                  />
                  <div v-else class="flex h-full w-full items-center justify-center bg-surface text-[11px] text-fg-faint">
                    IMG
                  </div>

                  <!-- Hover Action Overlay -->
                  <div
                    class="absolute inset-x-1 top-1 flex items-center justify-end gap-0.5 opacity-0 transition-opacity group-hover/img:opacity-100 group-focus-within/img:opacity-100"
                    @click.stop
                  >
                    <button
                      type="button"
                      class="flex h-6 w-6 items-center justify-center rounded-md bg-black/65 text-white backdrop-blur-xs transition-colors hover:bg-black/85"
                      title="插入到输入框光标处"
                      aria-label="插入到输入框"
                      @click="emit('insert-file', img)"
                    >
                      <AppIcon name="plus" class="h-3.5 w-3.5" :stroke-width="2.1" />
                    </button>
                    <button
                      v-if="img.message_id"
                      type="button"
                      class="flex h-6 w-6 items-center justify-center rounded-md bg-black/65 text-white backdrop-blur-xs transition-colors hover:bg-black/85"
                      title="定位到对应问答消息"
                      aria-label="定位到问答"
                      @click="emit('locate-file-message', img)"
                    >
                      <AppIcon name="message-locate" class="h-3.5 w-3.5" :stroke-width="1.95" />
                    </button>
                    <button
                      type="button"
                      class="flex h-6 w-6 items-center justify-center rounded-md bg-black/65 text-white backdrop-blur-xs transition-colors hover:bg-danger/90"
                      title="从当前工作区移除"
                      aria-label="移除"
                      :disabled="props.deletingFileId === img.id"
                      @click="onDeleteClick(img.id)"
                    >
                      <AppIcon name="close" class="h-3 w-3" :stroke-width="2.2" />
                    </button>
                  </div>
                </div>
              </div>

              <!-- Non-Image File Rows -->
              <div v-if="group.others.length" class="space-y-1.5">
                <div
                  v-for="f in group.others"
                  :key="f.id"
                  role="button"
                  tabindex="0"
                  class="focus-ring group flex cursor-pointer items-center gap-2 rounded-xl bg-canvas/80 px-2.5 py-2 transition-colors hover:bg-canvas"
                  :title="f.qa_snippet ? `${f.filename} · 问答：${f.qa_snippet}` : `点击预览 ${f.filename}`"
                  @click="renamingFileId !== f.id && emit('preview-file', f)"
                  @keydown.enter.self="renamingFileId !== f.id && emit('preview-file', f)"
                >
                  <span class="shrink-0 rounded-md bg-surface px-1.5 py-0.5 text-[10.5px] font-medium text-fg-muted">
                    {{ categoryLabel(f.category, f.ext) }}
                  </span>

                  <div class="min-w-0 flex-1" @click.stop="renamingFileId === f.id && $event.stopPropagation()">
                    <input
                      v-if="renamingFileId === f.id"
                      v-model="renameFileDraft"
                      type="text"
                      class="focus-ring w-full rounded bg-surface px-1.5 py-0.5 text-[13px] font-medium text-fg outline-none"
                      autofocus
                      @keydown.enter.prevent="submitFileRename(f)"
                      @keydown.esc.prevent="cancelFileRename"
                      @blur="submitFileRename(f)"
                    />
                    <p
                      v-else
                      class="truncate text-[13px] font-medium text-fg"
                      :title="f.filename"
                      @dblclick.stop="startFileRename(f)"
                    >
                      {{ f.filename }}
                    </p>
                    <div class="flex items-center gap-1.5 text-[11px] text-fg-faint">
                      <span class="tabular-nums">{{ formatFileSize(f.size_bytes) }}</span>
                      <span
                        v-if="f.source === 'assistant'"
                        class="rounded bg-accent-weak/80 px-1 text-[10px] font-medium text-accent"
                      >
                        AI
                      </span>
                      <span
                        v-if="f.index_status === 'indexing'"
                        class="inline-flex items-center gap-1 rounded bg-surface px-1 text-[10px] text-fg-muted"
                      >
                        <Spinner :size="9" />
                        索引中
                      </span>
                      <span v-else-if="f.qa_snippet" class="truncate opacity-80">· {{ f.qa_snippet }}</span>
                    </div>
                  </div>

                  <div class="flex shrink-0 items-center gap-0.5" @click.stop>
                    <button
                      type="button"
                      class="focus-ring flex h-6.5 w-6.5 items-center justify-center rounded-lg text-fg-faint transition-colors hover:bg-hover hover:text-fg"
                      aria-label="插入到输入框"
                      title="插入到输入框光标处"
                      @click="emit('insert-file', f)"
                    >
                      <AppIcon name="plus" class="h-3.5 w-3.5" :stroke-width="2" />
                    </button>
                    <button
                      v-if="f.message_id"
                      type="button"
                      class="focus-ring flex h-6.5 w-6.5 items-center justify-center rounded-lg text-fg-faint transition-colors hover:bg-hover hover:text-fg"
                      aria-label="定位到问答"
                      title="定位到对应问答消息"
                      @click="emit('locate-file-message', f)"
                    >
                      <AppIcon name="message-locate" class="h-3.5 w-3.5" :stroke-width="1.9" />
                    </button>
                    <button
                      type="button"
                      class="focus-ring hidden h-6.5 w-6.5 items-center justify-center rounded-lg text-fg-faint transition-colors hover:bg-hover hover:text-fg group-hover:flex"
                      aria-label="重命名"
                      title="重命名文件"
                      @click="startFileRename(f)"
                    >
                      <AppIcon name="edit" class="h-3.5 w-3.5" :stroke-width="1.9" />
                    </button>
                    <button
                      type="button"
                      class="focus-ring flex h-6.5 w-6.5 items-center justify-center rounded-lg text-fg-faint transition-colors hover:bg-hover hover:text-fg disabled:cursor-not-allowed disabled:opacity-60"
                      aria-label="下载文件"
                      title="下载"
                      :disabled="props.downloadingFileId === f.id"
                      @click="onDownloadClick(f)"
                    >
                      <Spinner v-if="props.downloadingFileId === f.id" :size="12" />
                      <AppIcon v-else name="download" class="h-3.5 w-3.5" :stroke-width="1.95" />
                    </button>
                    <button
                      type="button"
                      class="focus-ring flex h-6.5 w-6.5 items-center justify-center rounded-lg text-fg-faint transition-colors hover:bg-danger-weak hover:text-danger disabled:cursor-not-allowed disabled:opacity-60"
                      aria-label="从当前工作区移除"
                      title="从当前工作区移除（保留在资料库中）"
                      :disabled="props.deletingFileId === f.id"
                      @click="onDeleteClick(f.id)"
                    >
                      <Spinner v-if="props.deletingFileId === f.id" :size="12" />
                      <AppIcon v-else name="close" class="h-3.5 w-3.5" :stroke-width="2" />
                    </button>
                  </div>
                </div>
              </div>
            </div>

            <p class="pt-1 text-[11.5px] leading-relaxed text-fg-faint">
              点击「+」可将文件插入输入框光标处；双击文件名可内联重命名。
            </p>
          </div>

          <div
            v-else-if="!uploads.length"
            class="flex flex-1 flex-col items-center justify-center rounded-2xl border border-dashed border-line px-4 py-6 text-center"
          >
            <AppIcon name="file-upload" class="mb-2 h-6 w-6 text-fg-faint" :stroke-width="1.65" />
            <p class="text-[13px] font-medium text-fg-muted">工作区暂无文件</p>
            <p class="mt-1 text-[11.5px] leading-relaxed text-fg-faint">
              支持拖拽文件至此、点击「上传文件」或从个人资料库引用
            </p>
            <p class="mt-1.5 text-[11px] leading-relaxed text-fg-faint/85">
              {{ SUPPORTED_TYPES_SUMMARY }}
            </p>
          </div>
        </div>
      </section>
    </div>
    </template>

    <!-- Create Text File Modal -->
    <BaseModal :open="createModalOpen" title="新建工作区文件" width="34rem" @close="createModalOpen = false">
      <div class="space-y-3">
        <div>
          <label class="mb-1 block text-[12.5px] font-medium text-fg-muted">文件名</label>
          <input
            v-model="createFilename"
            type="text"
            placeholder="例如：notes.md、data.csv、report.html"
            class="focus-ring h-9 w-full rounded-xl bg-surface px-3 text-[13.5px] text-fg placeholder:text-fg-faint"
            @keydown.enter.prevent="submitCreateFile"
          />
          <div class="mt-1.5 flex flex-wrap gap-1">
            <button
              v-for="ext in QUICK_CREATE_EXTS"
              :key="ext"
              type="button"
              class="rounded-md bg-surface px-2 py-0.5 text-[11px] font-medium text-fg-muted hover:bg-hover hover:text-fg"
              @click="applyQuickExt(ext)"
            >
              {{ ext }}
            </button>
          </div>
        </div>
        <div>
          <label class="mb-1 block text-[12.5px] font-medium text-fg-muted">初始内容（可选）</label>
          <textarea
            v-model="createContent"
            v-scrollbar
            rows="7"
            spellcheck="false"
            placeholder="输入文本、Markdown、CSV 表格或代码内容…"
            class="custom-scrollbar focus-ring w-full resize-y rounded-xl bg-surface p-3 font-mono text-[12.5px] leading-relaxed text-fg placeholder:text-fg-faint"
          />
        </div>
        <p v-if="createError" class="text-[12px] text-danger">{{ createError }}</p>
      </div>
      <template #footer>
        <BaseButton variant="soft" rounded="full" @click="createModalOpen = false">取消</BaseButton>
        <BaseButton rounded="full" @click="submitCreateFile">创建</BaseButton>
      </template>
    </BaseModal>

    <!-- Library Quick Attach Modal -->
    <BaseModal :open="libraryOpen" title="从个人资料库引用文件" width="36rem" @close="!libraryAttaching && (libraryOpen = false)">
      <div class="space-y-3">
        <div class="flex flex-wrap items-center gap-2">
          <input
            v-model="libraryQuery"
            type="text"
            placeholder="搜索文件名或来源聊天…"
            class="focus-ring h-9 min-w-0 flex-1 rounded-xl bg-surface px-3 text-[13.5px] text-fg placeholder:text-fg-faint"
          />
        </div>

        <div v-scrollbar class="custom-scrollbar max-h-72 overflow-y-auto space-y-1.5 pr-1">
          <div v-if="libraryLoading" class="space-y-2 py-2">
            <div v-for="i in 3" :key="i" class="h-12 animate-pulse rounded-xl bg-surface" />
          </div>
          <p v-else-if="libraryError" class="py-6 text-center text-[13px] text-danger">{{ libraryError }}</p>
          <div v-else-if="filteredLibraryItems.length" class="space-y-1.5">
            <button
              v-for="item in filteredLibraryItems"
              :key="item.id"
              type="button"
              :disabled="existingFileIds.has(item.id)"
              class="focus-ring flex w-full items-center gap-2.5 rounded-xl border p-2 text-left transition-colors disabled:cursor-not-allowed disabled:opacity-55"
              :class="
                selectedLibraryIds.has(item.id)
                  ? 'border-accent bg-accent-weak/45'
                  : 'border-line bg-sidebar/60 hover:bg-surface'
              "
              @click="toggleLibrarySelect(item.id)"
            >
              <img
                v-if="fileThumbUrl(item)"
                :src="fileThumbUrl(item)!"
                :alt="item.filename"
                class="h-9 w-9 shrink-0 rounded-lg bg-surface object-cover"
              />
              <span v-else class="shrink-0 rounded bg-surface px-1.5 py-0.5 text-[10.5px] font-medium text-fg-muted">
                {{ categoryLabel(item.category, item.ext) }}
              </span>
              <span class="min-w-0 flex-1">
                <span class="block truncate text-[13px] font-medium text-fg">{{ item.filename }}</span>
                <span class="block truncate text-[11.5px] text-fg-faint">
                  {{ formatFileSize(item.size_bytes) }}
                  <template v-if="item.conversation_title"> · {{ item.conversation_title }}</template>
                </span>
              </span>
              <span v-if="existingFileIds.has(item.id)" class="shrink-0 text-[11px] text-fg-faint">已在工作区</span>
            </button>
          </div>
          <p v-else class="py-8 text-center text-[13px] text-fg-faint">
            资料库暂无可用文件
          </p>
        </div>
      </div>
      <template #footer>
        <BaseButton variant="soft" rounded="full" :disabled="libraryAttaching" @click="libraryOpen = false">取消</BaseButton>
        <BaseButton
          rounded="full"
          :loading="libraryAttaching"
          :disabled="selectedLibraryIds.size === 0"
          @click="confirmLibraryAttach"
        >
          引用选中 ({{ selectedLibraryIds.size }})
        </BaseButton>
      </template>
    </BaseModal>

    <!-- Assistant Avatar Crop Modal -->
    <AvatarCropModal
      v-if="isMainMode"
      :open="avatarCropOpen"
      :file="pendingAvatarFile"
      endpoint="/users/me/assistant/avatar"
      title="裁切助手头像"
      @close="avatarCropOpen = false; pendingAvatarFile = null"
      @uploaded="headerError = null"
    />

    <!-- Full Task Panel Drag Overlay -->
    <Transition
      enter-active-class="transition duration-150 ease-out"
      enter-from-class="opacity-0"
      enter-to-class="opacity-100"
      leave-active-class="transition duration-100 ease-in"
      leave-from-class="opacity-100"
      leave-to-class="opacity-0"
    >
      <div
        v-if="isDragging"
        class="pointer-events-none absolute inset-2 z-20 flex flex-col items-center justify-center rounded-2xl border-2 border-dashed px-5 text-center backdrop-blur-[2px]"
        :class="
          dragValid
            ? 'border-accent bg-sidebar/94 text-fg'
            : 'border-danger bg-danger-weak/94 text-danger'
        "
      >
        <p class="text-[14px] font-medium">
          {{ dragValid ? "松开以添加到当前对话文件区" : "不支持的文件类型" }}
        </p>
        <p class="mt-1 text-[12px] leading-relaxed opacity-85">
          {{ dragValid ? SUPPORTED_TYPES_SUMMARY : dragReason }}
        </p>
      </div>
    </Transition>
  </div>
</template>
