import { defineStore } from "pinia";
import { ref } from "vue";
import { api } from "../api/client";

export interface CanvasRevisionSummary {
  id: string;
  version: number;
  author: string;
  summary: string;
  created_at: string | null;
}

export interface CanvasDocumentItem {
  id: string;
  conversation_id: string;
  title: string;
  kind: "markdown" | "html" | "code" | "mermaid" | "svg" | "json" | "csv" | string;
  language: string;
  content?: string;
  version: number;
  created_at: string | null;
  updated_at: string | null;
  revisions?: CanvasRevisionSummary[];
}

export const useCanvasStore = defineStore("canvas", () => {
  const canvases = ref<CanvasDocumentItem[]>([]);
  const activeCanvas = ref<CanvasDocumentItem | null>(null);
  const open = ref(false);
  const loading = ref(false);
  const saving = ref(false);
  const error = ref<string | null>(null);

  async function fetchForConversation(conversationId: string) {
    if (!conversationId) {
      canvases.value = [];
      return;
    }
    try {
      canvases.value = await api.get<CanvasDocumentItem[]>(
        `/conversations/${encodeURIComponent(conversationId)}/canvases`,
      );
    } catch {
      canvases.value = [];
    }
  }

  async function openCanvas(canvasId: string) {
    loading.value = true;
    error.value = null;
    open.value = true;
    try {
      const detail = await api.get<CanvasDocumentItem>(`/canvases/${encodeURIComponent(canvasId)}`);
      activeCanvas.value = detail;
      upsertSummary(detail);
    } catch (e: any) {
      error.value = e?.detail?.detail ?? e?.message ?? "加载画布失败";
    } finally {
      loading.value = false;
    }
  }

  async function createCanvas(
    conversationId: string,
    payload: { title: string; kind?: string; language?: string; content?: string },
  ) {
    saving.value = true;
    error.value = null;
    try {
      const created = await api.post<CanvasDocumentItem>(
        `/conversations/${encodeURIComponent(conversationId)}/canvases`,
        payload,
      );
      activeCanvas.value = created;
      open.value = true;
      upsertSummary(created);
      return created;
    } catch (e: any) {
      error.value = e?.detail?.detail ?? e?.message ?? "创建画布失败";
      return null;
    } finally {
      saving.value = false;
    }
  }

  async function saveCanvas(
    canvasId: string,
    payload: { content?: string; title?: string; base_version?: number; summary?: string },
  ) {
    saving.value = true;
    error.value = null;
    try {
      const updated = await api.patch<CanvasDocumentItem>(
        `/canvases/${encodeURIComponent(canvasId)}`,
        payload,
      );
      activeCanvas.value = {
        ...updated,
        revisions: activeCanvas.value?.revisions,
      };
      upsertSummary(updated);
      // Refresh revision list quietly
      void refreshRevisions(canvasId);
      return updated;
    } catch (e: any) {
      error.value = e?.detail?.detail ?? e?.message ?? "保存画布失败";
      return null;
    } finally {
      saving.value = false;
    }
  }

  async function revertCanvas(canvasId: string, version: number) {
    saving.value = true;
    error.value = null;
    try {
      const updated = await api.post<CanvasDocumentItem>(
        `/canvases/${encodeURIComponent(canvasId)}/revert/${version}`,
      );
      activeCanvas.value = updated;
      upsertSummary(updated);
      void refreshRevisions(canvasId);
      return updated;
    } catch (e: any) {
      error.value = e?.detail?.detail ?? e?.message ?? "回滚版本失败";
      return null;
    } finally {
      saving.value = false;
    }
  }

  async function refreshRevisions(canvasId: string) {
    try {
      const detail = await api.get<CanvasDocumentItem>(`/canvases/${encodeURIComponent(canvasId)}`);
      if (activeCanvas.value?.id === canvasId) {
        activeCanvas.value = detail;
      }
    } catch {
      // ignore
    }
  }

  function upsertSummary(doc: CanvasDocumentItem) {
    const idx = canvases.value.findIndex((c) => c.id === doc.id);
    if (idx >= 0) {
      canvases.value[idx] = { ...canvases.value[idx], ...doc };
    } else {
      canvases.value.unshift(doc);
    }
  }

  function handleRealtimeCanvasEvent(event: "canvas.created" | "canvas.updated", payload: any, currentConvId: string | null) {
    if (!payload || !payload.id) return;
    if (currentConvId && payload.conversation_id && payload.conversation_id !== currentConvId) {
      return;
    }
    const doc = payload as CanvasDocumentItem;
    upsertSummary(doc);
    if (event === "canvas.created" || activeCanvas.value?.id === doc.id) {
      activeCanvas.value = {
        ...activeCanvas.value,
        ...doc,
      };
      open.value = true;
      void refreshRevisions(doc.id);
    }
  }

  function close() {
    open.value = false;
  }

  return {
    canvases,
    activeCanvas,
    open,
    loading,
    saving,
    error,
    fetchForConversation,
    openCanvas,
    createCanvas,
    saveCanvas,
    revertCanvas,
    handleRealtimeCanvasEvent,
    close,
  };
});
