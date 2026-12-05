import { defineStore } from "pinia";
import { ref } from "vue";
import { api } from "../api/client";
import type { Project, ProjectDetail, ProjectMemoryMode } from "../types";

export interface ProjectCreateInput {
  name: string;
  description?: string;
  icon?: string;
  color?: string;
  system_prompt?: string;
  default_model_id?: string | null;
  default_model_route?: string;
  default_skills?: string[];
  memory_mode?: ProjectMemoryMode;
}

export type ProjectUpdateInput = Partial<ProjectCreateInput> & {
  is_archived?: boolean;
  sort_order?: number;
};

export const useProjectsStore = defineStore("projects", () => {
  const projects = ref<Project[]>([]);
  const activeProjectId = ref<string | null>(null);
  const currentDetail = ref<ProjectDetail | null>(null);
  const loading = ref(false);

  async function fetchList(includeArchived = false) {
    loading.value = true;
    try {
      const qs = includeArchived ? "?include_archived=true" : "";
      projects.value = await api.get<Project[]>(`/projects${qs}`);
    } finally {
      loading.value = false;
    }
  }

  async function fetchDetail(projectId: string): Promise<ProjectDetail> {
    const detail = await api.get<ProjectDetail>(`/projects/${projectId}`);
    currentDetail.value = detail;
    const idx = projects.value.findIndex((p) => p.id === projectId);
    if (idx >= 0) {
      const next = [...projects.value];
      next[idx] = detail;
      projects.value = next;
    }
    return detail;
  }

  async function create(input: ProjectCreateInput): Promise<Project> {
    const created = await api.post<Project>("/projects", input);
    projects.value = [created, ...projects.value];
    return created;
  }

  async function update(projectId: string, input: ProjectUpdateInput): Promise<Project> {
    const updated = await api.patch<Project>(`/projects/${projectId}`, input);
    const idx = projects.value.findIndex((p) => p.id === projectId);
    if (idx >= 0) {
      const next = [...projects.value];
      next[idx] = updated;
      projects.value = next;
    }
    if (currentDetail.value?.id === projectId) {
      currentDetail.value = { ...currentDetail.value, ...updated };
    }
    return updated;
  }

  async function remove(projectId: string, deleteConversations = false) {
    const qs = deleteConversations ? "?delete_conversations=true" : "";
    await api.delete(`/projects/${projectId}${qs}`);
    projects.value = projects.value.filter((p) => p.id !== projectId);
    if (activeProjectId.value === projectId) activeProjectId.value = null;
    if (currentDetail.value?.id === projectId) currentDetail.value = null;
  }

  async function attachFiles(projectId: string, fileIds: string[]): Promise<ProjectDetail> {
    const detail = await api.post<ProjectDetail>(`/projects/${projectId}/files`, { file_ids: fileIds });
    currentDetail.value = detail;
    const idx = projects.value.findIndex((p) => p.id === projectId);
    if (idx >= 0) {
      const next = [...projects.value];
      next[idx] = detail;
      projects.value = next;
    }
    return detail;
  }

  async function detachFile(projectId: string, fileId: string) {
    await api.delete(`/projects/${projectId}/files/${fileId}`);
    if (currentDetail.value?.id === projectId) {
      currentDetail.value = {
        ...currentDetail.value,
        files: currentDetail.value.files.filter((f) => f.id !== fileId),
        file_count: Math.max(0, currentDetail.value.file_count - 1),
      };
    }
    const idx = projects.value.findIndex((p) => p.id === projectId);
    if (idx >= 0) {
      const next = [...projects.value];
      next[idx] = { ...next[idx], file_count: Math.max(0, next[idx].file_count - 1) };
      projects.value = next;
    }
  }

  function setActiveProject(projectId: string | null) {
    activeProjectId.value = projectId;
  }

  function reset() {
    projects.value = [];
    activeProjectId.value = null;
    currentDetail.value = null;
    loading.value = false;
  }

  return {
    projects,
    activeProjectId,
    currentDetail,
    loading,
    fetchList,
    fetchDetail,
    create,
    update,
    remove,
    attachFiles,
    detachFile,
    setActiveProject,
    reset,
  };
});
