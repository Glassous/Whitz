import { defineStore } from "pinia";
import { computed, ref } from "vue";
import { api } from "../api/client";
import type { MembershipTier, PublicModelItem, PublicModelList } from "../types";

const STORAGE_KEY = "whitz_selected_model";

function readStoredModelId(): string | null {
  try {
    const v = localStorage.getItem(STORAGE_KEY);
    return v && v.trim() ? v.trim() : null;
  } catch {
    return null;
  }
}

export const useModelsStore = defineStore("models", () => {
  const items = ref<PublicModelItem[]>([]);
  const tier = ref<MembershipTier>("free");
  const defaultModelId = ref<string | null>(null);
  const selectedModelId = ref<string | null>(readStoredModelId());
  const loading = ref(false);
  const loaded = ref(false);
  const error = ref<string | null>(null);

  const selectedModel = computed<PublicModelItem | null>(() => {
    if (!selectedModelId.value) return null;
    return items.value.find((m) => m.id === selectedModelId.value && m.accessible) ?? null;
  });

  const activeLabel = computed(() => {
    if (selectedModel.value) return selectedModel.value.display_name;
    return "Auto";
  });

  const activeMultiplier = computed(() => selectedModel.value?.credit_multiplier ?? null);

  function selectModel(modelId: string | null): boolean {
    if (!modelId) {
      selectedModelId.value = null;
      try {
        localStorage.removeItem(STORAGE_KEY);
      } catch {
        /* ignore */
      }
      return true;
    }
    const found = items.value.find((m) => m.id === modelId);
    if (!found || !found.accessible) {
      return false;
    }
    selectedModelId.value = found.id;
    try {
      localStorage.setItem(STORAGE_KEY, found.id);
    } catch {
      /* ignore */
    }
    return true;
  }

  async function fetch(force = false): Promise<void> {
    if (loading.value || (loaded.value && !force)) return;
    loading.value = true;
    error.value = null;
    try {
      const res = await api.get<PublicModelList>("/models");
      items.value = Array.isArray(res.items) ? res.items : [];
      tier.value = res.tier ?? "free";
      defaultModelId.value = res.default_model_id ?? null;
      loaded.value = true;
      if (selectedModelId.value) {
        const current = items.value.find((m) => m.id === selectedModelId.value);
        if (!current || !current.accessible) {
          selectModel(null);
        }
      }
    } catch (e: any) {
      error.value = e?.detail?.detail ?? e?.message ?? "加载模型列表失败";
    } finally {
      loading.value = false;
    }
  }

  function reset(): void {
    items.value = [];
    defaultModelId.value = null;
    loading.value = false;
    loaded.value = false;
    error.value = null;
  }

  return {
    items,
    tier,
    defaultModelId,
    selectedModelId,
    selectedModel,
    activeLabel,
    activeMultiplier,
    loading,
    loaded,
    error,
    selectModel,
    fetch,
    reset,
  };
});
