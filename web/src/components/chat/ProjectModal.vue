<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { useFilesStore } from "../../stores/files";
import { useModelsStore } from "../../stores/models";
import { useProjectsStore } from "../../stores/projects";
import type { LibraryFileItem, Project, ProjectDetail, ProjectMemoryMode } from "../../types";
import BaseButton from "../ui/BaseButton.vue";
import BaseModal from "../ui/BaseModal.vue";

const props = defineProps<{
  open: boolean;
  project?: Project | null;
}>();

const emit = defineEmits<{
  close: [];
  saved: [project: Project];
  deleted: [projectId: string];
}>();

const projectsStore = useProjectsStore();
const filesStore = useFilesStore();
const modelsStore = useModelsStore();

const name = ref("");
const icon = ref("📁");
const description = ref("");
const systemPrompt = ref("");
const memoryMode = ref<ProjectMemoryMode>("inherit");
const defaultModelId = ref<string | null>(null);
const selectedFileIds = ref<string[]>([]);
const saving = ref(false);
const deleting = ref(false);
const error = ref<string | null>(null);
const detail = ref<ProjectDetail | null>(null);
const libraryOptions = ref<LibraryFileItem[]>([]);

const isEdit = computed(() => Boolean(props.project?.id));

watch(
  () => props.open,
  async (val) => {
    if (!val) return;
    error.value = null;
    if (!libraryOptions.value.length) {
      filesStore.fetchLibraryFiles({ page_size: 50 }).then((list) => {
        libraryOptions.value = list;
      }).catch(() => {});
    }
    if (props.project) {
      name.value = props.project.name;
      icon.value = props.project.icon || "📁";
      description.value = props.project.description || "";
      systemPrompt.value = props.project.system_prompt || "";
      memoryMode.value = props.project.memory_mode || "inherit";
      defaultModelId.value = props.project.default_model_id ?? null;
      try {
        const d = await projectsStore.fetchDetail(props.project.id);
        detail.value = d;
        selectedFileIds.value = d.files.map((f) => f.id);
      } catch {
        detail.value = null;
        selectedFileIds.value = [];
      }
    } else {
      name.value = "";
      icon.value = "📁";
      description.value = "";
      systemPrompt.value = "";
      memoryMode.value = "inherit";
      defaultModelId.value = null;
      detail.value = null;
      selectedFileIds.value = [];
    }
  },
);

async function onSave() {
  const trimmed = name.value.trim();
  if (!trimmed) {
    error.value = "请输入项目名称";
    return;
  }
  saving.value = true;
  error.value = null;
  try {
    let saved: Project;
    if (isEdit.value && props.project) {
      saved = await projectsStore.update(props.project.id, {
        name: trimmed,
        icon: icon.value.trim() || "📁",
        description: description.value.trim(),
        system_prompt: systemPrompt.value.trim(),
        memory_mode: memoryMode.value,
        default_model_id: defaultModelId.value,
      });
      const existingIds = new Set((detail.value?.files ?? []).map((f) => f.id));
      const toAdd = selectedFileIds.value.filter((id) => !existingIds.has(id));
      const toRemove = [...existingIds].filter((id) => !selectedFileIds.value.includes(id));
      if (toAdd.length) await projectsStore.attachFiles(saved.id, toAdd);
      for (const fid of toRemove) {
        await projectsStore.detachFile(saved.id, fid);
      }
    } else {
      saved = await projectsStore.create({
        name: trimmed,
        icon: icon.value.trim() || "📁",
        description: description.value.trim(),
        system_prompt: systemPrompt.value.trim(),
        memory_mode: memoryMode.value,
        default_model_id: defaultModelId.value,
      });
      if (selectedFileIds.value.length) {
        await projectsStore.attachFiles(saved.id, selectedFileIds.value);
      }
    }
    emit("saved", saved);
    emit("close");
  } catch (e: any) {
    error.value = e?.detail ?? e?.message ?? "保存项目失败";
  } finally {
    saving.value = false;
  }
}

async function onDelete() {
  if (!props.project || deleting.value) return;
  deleting.value = true;
  try {
    await projectsStore.remove(props.project.id, false);
    emit("deleted", props.project.id);
    emit("close");
  } catch (e: any) {
    error.value = e?.detail ?? e?.message ?? "删除项目失败";
  } finally {
    deleting.value = false;
  }
}

function toggleFile(id: string) {
  if (selectedFileIds.value.includes(id)) {
    selectedFileIds.value = selectedFileIds.value.filter((x) => x !== id);
  } else {
    selectedFileIds.value = [...selectedFileIds.value, id];
  }
}
</script>

<template>
  <BaseModal :open="open" :title="isEdit ? '编辑项目空间' : '新建项目空间'" @close="emit('close')">
    <div class="space-y-3.5 text-sm">
      <div class="flex gap-2.5">
        <div class="w-16 shrink-0">
          <label class="mb-1 block text-xs font-medium text-fg-muted">图标</label>
          <input
            v-model="icon"
            type="text"
            maxlength="8"
            class="w-full rounded-xl border border-border bg-surface-2 px-2 py-2 text-center text-sm focus:border-accent focus:outline-none"
          />
        </div>
        <div class="flex-1">
          <label class="mb-1 block text-xs font-medium text-fg-muted">项目名称</label>
          <input
            v-model="name"
            type="text"
            maxlength="120"
            placeholder="例如：Q4 产品规划 / 论文写作"
            class="w-full rounded-xl border border-border bg-surface-2 px-3 py-2 text-xs text-fg focus:border-accent focus:outline-none"
          />
        </div>
      </div>

      <div>
        <label class="mb-1 block text-xs font-medium text-fg-muted">项目简介（可选）</label>
        <input
          v-model="description"
          type="text"
          maxlength="500"
          placeholder="一句话描述项目目标"
          class="w-full rounded-xl border border-border bg-surface-2 px-3 py-2 text-xs text-fg focus:border-accent focus:outline-none"
        />
      </div>

      <div>
        <label class="mb-1 block text-xs font-medium text-fg-muted">专属系统提示词（将自动注入项目内所有对话）</label>
        <textarea
          v-model="systemPrompt"
          rows="3"
          maxlength="8000"
          placeholder="例如：你正在协助我完成某研发项目，请遵循……"
          class="w-full rounded-xl border border-border bg-surface-2 px-3 py-2 text-xs text-fg focus:border-accent focus:outline-none"
        />
      </div>

      <div class="grid gap-3 sm:grid-cols-2">
        <div>
          <label class="mb-1 block text-xs font-medium text-fg-muted">记忆隔离模式</label>
          <select
            v-model="memoryMode"
            class="w-full rounded-xl border border-border bg-surface-2 px-3 py-2 text-xs text-fg focus:border-accent focus:outline-none"
          >
            <option value="inherit">继承全局记忆</option>
            <option value="isolated">仅项目内隔离（不注入全局记忆）</option>
          </select>
        </div>
        <div>
          <label class="mb-1 block text-xs font-medium text-fg-muted">默认模型（可选）</label>
          <select
            v-model="defaultModelId"
            class="w-full rounded-xl border border-border bg-surface-2 px-3 py-2 text-xs text-fg focus:border-accent focus:outline-none"
          >
            <option :value="null">跟随全局 Auto / 选择</option>
            <option v-for="m in modelsStore.items" :key="m.id" :value="m.id">
              {{ m.display_name }}
            </option>
          </select>
        </div>
      </div>

      <div v-if="libraryOptions.length">
        <label class="mb-1 block text-xs font-medium text-fg-muted">
          绑定项目知识库文件（已选 {{ selectedFileIds.length }}）
        </label>
        <div class="max-h-36 space-y-1 overflow-y-auto rounded-xl border border-border bg-surface-2/60 p-2">
          <label
            v-for="f in libraryOptions"
            :key="f.id"
            class="flex cursor-pointer items-center gap-2 rounded-lg px-2 py-1 text-xs hover:bg-surface"
          >
            <input
              type="checkbox"
              :checked="selectedFileIds.includes(f.id)"
              class="rounded border-border"
              @change="toggleFile(f.id)"
            />
            <span class="truncate text-fg">{{ f.filename }}</span>
          </label>
        </div>
      </div>

      <p v-if="error" role="alert" class="text-xs text-danger">{{ error }}</p>
    </div>

    <template #footer>
      <BaseButton
        v-if="isEdit"
        variant="danger"
        rounded="full"
        :loading="deleting"
        @click="onDelete"
      >
        删除项目
      </BaseButton>
      <div class="flex-1" />
      <BaseButton variant="soft" rounded="full" @click="emit('close')">取消</BaseButton>
      <BaseButton variant="primary" rounded="full" :loading="saving" @click="onSave">
        保存
      </BaseButton>
    </template>
  </BaseModal>
</template>
