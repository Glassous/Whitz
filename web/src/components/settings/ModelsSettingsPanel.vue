<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { api } from "../../api/client";
import { useAuthStore } from "../../stores/auth";

function readableError(e: unknown): string {
  const err = e as { detail?: { detail?: string }; message?: string } | null;
  return err?.detail?.detail ?? err?.message ?? "操作失败";
}
import { useModelsStore } from "../../stores/models";
import type { ImageModelItem } from "../../types";
import AppIcon from "../ui/AppIcon.vue";
import BaseBadge from "../ui/BaseBadge.vue";

const auth = useAuthStore();
const modelsStore = useModelsStore();

const imageModels = ref<ImageModelItem[]>([]);
const imageDefaultId = ref<string | null>(null);
const selectedImageModelId = ref<string | null>(auth.user?.preferred_image_model_id ?? null);
const imageLoading = ref(false);
const savingImage = ref(false);
const statusMsg = ref<string | null>(null);
const errorMsg = ref<string | null>(null);

const selectedLlmId = computed(() => modelsStore.selectedModelId);

async function loadImageModels() {
  imageLoading.value = true;
  try {
    const res = await api.get<{
      default_model_id: string | null;
      preferred_model_id: string | null;
      items: ImageModelItem[];
    }>("/models/image");
    imageModels.value = Array.isArray(res.items) ? res.items : [];
    imageDefaultId.value = res.default_model_id ?? null;
    selectedImageModelId.value = res.preferred_model_id ?? auth.user?.preferred_image_model_id ?? null;
  } catch (err) {
    errorMsg.value = readableError(err);
  } finally {
    imageLoading.value = false;
  }
}

async function selectLlm(modelId: string | null) {
  errorMsg.value = null;
  if (modelId === null) {
    const ok = await modelsStore.selectModel(null);
    if (!ok) {
      errorMsg.value = modelsStore.error || "保存模型选择失败";
      return;
    }
    statusMsg.value = "已切换主对话模型为 Auto 智能路由";
    return;
  }
  const ok = await modelsStore.selectModel(modelId);
  if (!ok) {
    const target = modelsStore.items.find((m) => m.id === modelId);
    errorMsg.value =
      modelsStore.error ||
      (target ? `「${target.display_name}」需要 ${target.min_tier.toUpperCase()} 会员` : "该模型当前不可用");
    return;
  }
  const target = modelsStore.items.find((m) => m.id === modelId);
  statusMsg.value = target ? `已切换主对话模型为「${target.display_name}」` : "已更新主对话模型";
}

async function selectImageModel(modelId: string | null) {
  if (savingImage.value) return;
  errorMsg.value = null;
  if (modelId) {
    const target = imageModels.value.find((m) => m.id === modelId);
    if (target && !target.accessible) {
      errorMsg.value = `「${target.display_name}」需要 ${target.min_tier.toUpperCase()} 会员`;
      return;
    }
  }
  savingImage.value = true;
  try {
    const updatedUser = await api.patch<typeof auth.user>("/users/me", {
      preferred_image_model_id: modelId,
    });
    if (updatedUser) {
      auth.user = updatedUser;
    }
    selectedImageModelId.value = modelId;
    const target = modelId ? imageModels.value.find((m) => m.id === modelId) : null;
    statusMsg.value = target ? `已切换默认生图模型为「${target.display_name}」` : "已切换生图模型为跟随系统默认";
  } catch (err) {
    errorMsg.value = readableError(err);
  } finally {
    savingImage.value = false;
  }
}

watch(
  () => auth.user?.preferred_image_model_id,
  (nextId) => {
    selectedImageModelId.value = nextId ?? null;
  },
);

onMounted(() => {
  void modelsStore.fetch();
  void loadImageModels();
});
</script>

<template>
  <div class="space-y-8">
    <div v-if="statusMsg" class="rounded-xl bg-accent-weak/60 px-3.5 py-2.5 text-[13px] text-accent">
      {{ statusMsg }}
    </div>
    <div v-if="errorMsg" class="rounded-xl bg-danger-weak px-3.5 py-2.5 text-[13px] text-danger">
      {{ errorMsg }}
    </div>

    <!-- Section 1: LLM Models -->
    <section class="space-y-3">
      <div>
        <h3 class="text-[15px] font-semibold text-fg">主对话模型（LLM）</h3>
        <p class="mt-0.5 text-[13px] text-fg-muted">
          选择默认对话模型；若选择 Auto，系统将根据任务复杂度自动路由最优模型。
        </p>
      </div>

      <div class="space-y-2">
        <button
          type="button"
          class="focus-ring flex w-full items-start justify-between gap-3 rounded-2xl border p-3.5 text-left transition-colors"
          :class="
            selectedLlmId === null
              ? 'border-accent bg-accent-weak/35'
              : 'border-line bg-sidebar/60 hover:border-line-strong hover:bg-surface'
          "
          @click="selectLlm(null)"
        >
          <div class="min-w-0 flex-1">
            <div class="flex items-center gap-2">
              <span class="text-[14px] font-semibold text-fg">Auto 智能路由</span>
              <BaseBadge tone="gray">推荐</BaseBadge>
            </div>
            <p class="mt-1 text-[12.5px] leading-relaxed text-fg-muted">
              在当前会员可用模型内，结合日常问答、多模态视觉与深度推理自动匹配最优模型。
            </p>
          </div>
          <AppIcon
            v-if="selectedLlmId === null"
            name="check"
            class="mt-0.5 h-4.5 w-4.5 shrink-0 text-accent"
            :stroke-width="2.2"
          />
        </button>

        <button
          v-for="m in modelsStore.items"
          :key="m.id"
          type="button"
          class="focus-ring flex w-full items-start justify-between gap-3 rounded-2xl border p-3.5 text-left transition-colors"
          :class="[
            selectedLlmId === m.id
              ? 'border-accent bg-accent-weak/35'
              : 'border-line bg-sidebar/60 hover:border-line-strong hover:bg-surface',
            !m.accessible ? 'opacity-65' : '',
          ]"
          @click="selectLlm(m.id)"
        >
          <div class="min-w-0 flex-1">
            <div class="flex flex-wrap items-center gap-1.5">
              <span class="text-[14px] font-semibold text-fg">{{ m.display_name }}</span>
              <span v-if="m.provider_name" class="text-[12px] text-fg-faint">· {{ m.provider_name }}</span>
              <BaseBadge tone="gray">{{ m.credit_multiplier }}x</BaseBadge>
              <BaseBadge v-if="m.supports_vision" tone="gray">视觉</BaseBadge>
              <BaseBadge v-if="m.supports_thinking" tone="gray">思考</BaseBadge>
              <BaseBadge v-if="!m.accessible" tone="amber">需 {{ m.min_tier.toUpperCase() }}</BaseBadge>
            </div>
            <p class="mt-1 text-[12.5px] leading-relaxed text-fg-muted">
              {{ m.description || "暂无模型介绍" }}
            </p>
          </div>
          <AppIcon
            v-if="selectedLlmId === m.id"
            name="check"
            class="mt-0.5 h-4.5 w-4.5 shrink-0 text-accent"
            :stroke-width="2.2"
          />
        </button>
      </div>
    </section>

    <!-- Section 2: Image Generation Models -->
    <section class="space-y-3 border-t border-line pt-6">
      <div>
        <h3 class="text-[15px] font-semibold text-fg">生图模型（内置绘图与改图）</h3>
        <p class="mt-0.5 text-[13px] text-fg-muted">
          对话中触发图片生成或修改工作区图片时将默认使用此处选定的模型，主页无需额外选择。
        </p>
      </div>

      <div v-if="imageLoading && !imageModels.length" class="py-4 text-[13px] text-fg-muted">
        加载生图模型中…
      </div>
      <div v-else-if="!imageModels.length" class="rounded-2xl border border-line bg-sidebar/40 p-4 text-[13px] text-fg-muted">
        管理员尚未配置可用的生图模型。
      </div>
      <div v-else class="space-y-2">
        <button
          type="button"
          class="focus-ring flex w-full items-start justify-between gap-3 rounded-2xl border p-3.5 text-left transition-colors"
          :class="
            !selectedImageModelId
              ? 'border-accent bg-accent-weak/35'
              : 'border-line bg-sidebar/60 hover:border-line-strong hover:bg-surface'
          "
          :disabled="savingImage"
          @click="selectImageModel(null)"
        >
          <div class="min-w-0 flex-1">
            <div class="flex items-center gap-2">
              <span class="text-[14px] font-semibold text-fg">跟随系统默认</span>
              <BaseBadge tone="gray">自动</BaseBadge>
            </div>
            <p class="mt-1 text-[12.5px] leading-relaxed text-fg-muted">
              使用当前会员档位下管理员指定的默认生图模型。
            </p>
          </div>
          <AppIcon
            v-if="!selectedImageModelId"
            name="check"
            class="mt-0.5 h-4.5 w-4.5 shrink-0 text-accent"
            :stroke-width="2.2"
          />
        </button>

        <button
          v-for="m in imageModels"
          :key="m.id"
          type="button"
          class="focus-ring flex w-full items-start justify-between gap-3 rounded-2xl border p-3.5 text-left transition-colors"
          :class="[
            selectedImageModelId === m.id
              ? 'border-accent bg-accent-weak/35'
              : 'border-line bg-sidebar/60 hover:border-line-strong hover:bg-surface',
            !m.accessible ? 'opacity-65' : '',
          ]"
          :disabled="savingImage"
          @click="selectImageModel(m.id)"
        >
          <div class="min-w-0 flex-1">
            <div class="flex flex-wrap items-center gap-1.5">
              <span class="text-[14px] font-semibold text-fg">{{ m.display_name }}</span>
              <span v-if="m.provider_name" class="text-[12px] text-fg-faint">· {{ m.provider_name }}</span>
              <BaseBadge tone="gray">{{ m.credits_per_image }} 积分/次</BaseBadge>
              <BaseBadge v-if="m.supports_edits" tone="gray">支持改图</BaseBadge>
              <BaseBadge v-if="m.id === imageDefaultId" tone="brand">系统默认</BaseBadge>
              <BaseBadge v-if="!m.accessible" tone="amber">需 {{ m.min_tier.toUpperCase() }}</BaseBadge>
            </div>
            <p class="mt-1 text-[12.5px] leading-relaxed text-fg-muted">
              {{ m.description || `支持比例：${m.supported_ratios.join(" / ")}` }}
            </p>
            <p v-if="m.description" class="mt-1 text-[11.5px] text-fg-faint">
              支持比例：{{ m.supported_ratios.join(" / ") }}
            </p>
          </div>
          <AppIcon
            v-if="selectedImageModelId === m.id"
            name="check"
            class="mt-0.5 h-4.5 w-4.5 shrink-0 text-accent"
            :stroke-width="2.2"
          />
        </button>
      </div>
    </section>
  </div>
</template>
