import { defineStore } from "pinia";
import { computed, ref } from "vue";
import { api, getUserStorageKey } from "../api/client";
import type { MembershipTier, PublicModelItem, PublicModelList, User } from "../types";
import { useAuthStore } from "./auth";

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

  function writeStoredModelId(modelId: string | null): void {
    try {
      if (modelId) {
        localStorage.setItem(STORAGE_KEY, modelId);
      } else {
        localStorage.removeItem(STORAGE_KEY);
      }
    } catch {
      /* ignore */
    }
  }

  function syncFromServer(modelId: string | null): void {
    if (!modelId) {
      selectedModelId.value = null;
      writeStoredModelId(null);
      return;
    }
    if (loaded.value) {
      const found = items.value.find((m) => m.id === modelId);
      if (!found || !found.accessible) {
        selectedModelId.value = null;
        writeStoredModelId(null);
        return;
      }
    }
    selectedModelId.value = modelId;
    writeStoredModelId(modelId);
  }

  async function selectModel(modelId: string | null): Promise<boolean> {
    error.value = null;
    const prevId = selectedModelId.value;
    if (modelId) {
      const found = items.value.find((m) => m.id === modelId);
      if (!found || !found.accessible) {
        return false;
      }
    }

    syncFromServer(modelId);

    const auth = useAuthStore();
    if (!auth.isAuthenticated) {
      return true;
    }

    try {
      const updatedUser = await api.patch<User>("/users/me", {
        preferred_model_id: modelId,
      });
      if (updatedUser) {
        auth.user = updatedUser;
        try {
          localStorage.setItem(getUserStorageKey(), JSON.stringify(updatedUser));
        } catch {
          /* ignore */
        }
        syncFromServer(updatedUser.preferred_model_id ?? null);
      }
      return true;
    } catch (e: any) {
      syncFromServer(prevId);
      error.value = e?.detail?.detail ?? e?.message ?? "保存模型选择失败";
      return false;
    }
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
      if (res.preferred_model_id !== undefined) {
        syncFromServer(res.preferred_model_id ?? null);
      } else if (selectedModelId.value) {
        const current = items.value.find((m) => m.id === selectedModelId.value);
        if (!current || !current.accessible) {
          syncFromServer(null);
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
    selectedModelId.value = null;
    writeStoredModelId(null);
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
    syncFromServer,
    selectModel,
    fetch,
    reset,
  };
});
