<script setup lang="ts">
import { onMounted, ref } from "vue";
import { api } from "../../api/client";
import type { McpToolSchema, UserMcpProbeResult, UserMcpServer } from "../../types";
import AppIcon from "../ui/AppIcon.vue";
import BaseBadge from "../ui/BaseBadge.vue";
import BaseButton from "../ui/BaseButton.vue";
import BaseModal from "../ui/BaseModal.vue";
import FormError from "../ui/FormError.vue";
import Spinner from "../ui/Spinner.vue";

interface McpTemplateItem {
  id: string;
  name: string;
  slug: string;
  category: string;
  description: string;
  transport: "streamable_http" | "sse";
  url: string;
  auth_type: "none" | "bearer" | "headers";
  header_key?: string;
  credential_label?: string;
  docs_hint?: string;
}

const servers = ref<UserMcpServer[]>([]);
const templates = ref<McpTemplateItem[]>([]);
const templatesExpanded = ref(true);
const loading = ref(true);
const error = ref<string | null>(null);
const feedback = ref<string | null>(null);
const expandedIds = ref<Record<string, boolean>>({});
const busyId = ref<string | null>(null);

// JSON quick import modal state
const jsonModalOpen = ref(false);
const jsonRawInput = ref("");
const jsonImporting = ref(false);
const jsonError = ref<string | null>(null);
const activeTemplateHint = ref<string | null>(null);

// Create / Edit modal state
const modalOpen = ref(false);
const editingId = ref<string | null>(null);
const formName = ref("");
const formSlug = ref("");
const formDesc = ref("");
const formTransport = ref<"streamable_http" | "sse">("streamable_http");
const formUrl = ref("");
const formAuthType = ref<"none" | "bearer" | "headers">("none");
const formToken = ref("");
const formHeadersRaw = ref("");
const formEnabled = ref(true);
const saving = ref(false);
const probing = ref(false);
const probeResult = ref<UserMcpProbeResult | null>(null);
const formError = ref<string | null>(null);

const deleteTarget = ref<UserMcpServer | null>(null);
const deleting = ref(false);

function extractError(e: any, fallback: string): string {
  const detail = e?.detail;
  if (typeof detail === "string") return detail;
  if (detail && typeof detail === "object" && typeof detail.detail === "string") return detail.detail;
  return e?.message ?? fallback;
}

function parseHeaderLines(raw: string): Record<string, string> | undefined {
  const out: Record<string, string> = {};
  for (const line of raw.split(/\r?\n/)) {
    const idx = line.indexOf(":");
    if (idx <= 0) continue;
    const k = line.slice(0, idx).trim();
    const v = line.slice(idx + 1).trim();
    if (k && v) out[k] = v;
  }
  return Object.keys(out).length ? out : undefined;
}

async function fetchServers() {
  loading.value = true;
  error.value = null;
  try {
    const [srvList, tplList] = await Promise.all([
      api.get<UserMcpServer[]>("/mcp-servers"),
      api.get<McpTemplateItem[]>("/mcp-servers/templates").catch(() => []),
    ]);
    servers.value = srvList;
    templates.value = tplList;
  } catch (e) {
    error.value = extractError(e, "加载外部 MCP 服务列表失败");
  } finally {
    loading.value = false;
  }
}

function applyTemplate(tpl: McpTemplateItem) {
  editingId.value = null;
  formName.value = tpl.name;
  formSlug.value = tpl.slug;
  formDesc.value = tpl.description;
  formTransport.value = tpl.transport === "sse" ? "sse" : "streamable_http";
  formUrl.value = tpl.url;
  formAuthType.value = tpl.auth_type;
  formToken.value = "";
  formHeadersRaw.value = tpl.auth_type === "headers" && tpl.header_key ? `${tpl.header_key}: ` : "";
  formEnabled.value = true;
  probeResult.value = null;
  formError.value = null;
  activeTemplateHint.value = [tpl.credential_label, tpl.docs_hint].filter(Boolean).join(" — ");
  modalOpen.value = true;
}

async function importFromJson() {
  if (!jsonRawInput.value.trim()) return;
  jsonImporting.value = true;
  jsonError.value = null;
  feedback.value = null;
  try {
    const created = await api.post<UserMcpServer[]>("/mcp-servers/import-json", {
      raw_json: jsonRawInput.value,
      sync_on_create: true,
    });
    servers.value.push(...created);
    feedback.value = `已通过 JSON 导入 ${created.length} 个远程 MCP 服务`;
    jsonModalOpen.value = false;
    jsonRawInput.value = "";
  } catch (e) {
    jsonError.value = extractError(e, "JSON 导入失败");
  } finally {
    jsonImporting.value = false;
  }
}

function openCreateModal() {
  editingId.value = null;
  activeTemplateHint.value = null;
  formName.value = "";
  formSlug.value = "";
  formDesc.value = "";
  formTransport.value = "streamable_http";
  formUrl.value = "";
  formAuthType.value = "none";
  formToken.value = "";
  formHeadersRaw.value = "";
  formEnabled.value = true;
  probeResult.value = null;
  formError.value = null;
  modalOpen.value = true;
}

function openEditModal(srv: UserMcpServer) {
  editingId.value = srv.id;
  formName.value = srv.name;
  formSlug.value = srv.slug;
  formDesc.value = srv.description || "";
  formTransport.value = srv.transport === "sse" ? "sse" : "streamable_http";
  formUrl.value = srv.url;
  formAuthType.value =
    srv.auth_type === "bearer" || srv.auth_type === "headers" ? srv.auth_type : "none";
  formToken.value = "";
  formHeadersRaw.value = "";
  formEnabled.value = srv.enabled;
  probeResult.value = null;
  formError.value = null;
  modalOpen.value = true;
}

async function testConnection() {
  probing.value = true;
  probeResult.value = null;
  formError.value = null;
  try {
    const res = await api.post<UserMcpProbeResult & { detected_transport?: string }>("/mcp-servers/probe", {
      transport: "auto",
      url: formUrl.value.trim(),
      auth_type: formAuthType.value,
      token: formAuthType.value === "bearer" ? formToken.value.trim() || null : null,
      headers: formAuthType.value === "headers" ? parseHeaderLines(formHeadersRaw.value) : undefined,
    });
    probeResult.value = res;
    if (res.ok && (res.detected_transport === "sse" || res.detected_transport === "streamable_http")) {
      formTransport.value = res.detected_transport;
    }
  } catch (e) {
    formError.value = extractError(e, "测试连接失败");
  } finally {
    probing.value = false;
  }
}

async function saveServer() {
  saving.value = true;
  formError.value = null;
  feedback.value = null;
  try {
    if (editingId.value) {
      const updated = await api.patch<UserMcpServer>(`/mcp-servers/${editingId.value}`, {
        name: formName.value.trim(),
        description: formDesc.value.trim(),
        transport: formTransport.value,
        url: formUrl.value.trim(),
        auth_type: formAuthType.value,
        ...(formAuthType.value === "bearer" && formToken.value.trim()
          ? { token: formToken.value.trim() }
          : {}),
        ...(formAuthType.value === "headers" && parseHeaderLines(formHeadersRaw.value)
          ? { headers: parseHeaderLines(formHeadersRaw.value) }
          : {}),
        enabled: formEnabled.value,
      });
      servers.value = servers.value.map((s) => (s.id === updated.id ? updated : s));
      feedback.value = `已更新外部 MCP「${updated.name}」`;
    } else {
      const created = await api.post<UserMcpServer>("/mcp-servers", {
        name: formName.value.trim(),
        slug: formSlug.value.trim() || null,
        description: formDesc.value.trim(),
        transport: formTransport.value,
        url: formUrl.value.trim(),
        auth_type: formAuthType.value,
        token: formAuthType.value === "bearer" ? formToken.value.trim() || null : null,
        headers: formAuthType.value === "headers" ? parseHeaderLines(formHeadersRaw.value) : undefined,
        enabled: formEnabled.value,
      });
      servers.value.push(created);
      feedback.value = `已接入外部 MCP「${created.name}」（发现 ${created.tools.length} 个工具）`;
    }
    modalOpen.value = false;
  } catch (e) {
    formError.value = extractError(e, "保存 MCP 配置失败");
  } finally {
    saving.value = false;
  }
}

async function toggleServerEnabled(srv: UserMcpServer) {
  busyId.value = srv.id;
  error.value = null;
  try {
    const updated = await api.patch<UserMcpServer>(`/mcp-servers/${srv.id}`, {
      enabled: !srv.enabled,
    });
    servers.value = servers.value.map((s) => (s.id === updated.id ? updated : s));
  } catch (e) {
    error.value = extractError(e, "切换启用状态失败");
  } finally {
    busyId.value = null;
  }
}

async function syncServer(srv: UserMcpServer) {
  busyId.value = srv.id;
  error.value = null;
  feedback.value = null;
  try {
    const updated = await api.post<UserMcpServer>(`/mcp-servers/${srv.id}/sync`);
    servers.value = servers.value.map((s) => (s.id === updated.id ? updated : s));
    feedback.value =
      updated.last_status === "connected"
        ? `「${updated.name}」同步成功，共 ${updated.tools.length} 个工具`
        : `「${updated.name}」同步失败：${updated.last_error || "未知错误"}`;
  } catch (e) {
    error.value = extractError(e, "同步远程工具失败");
  } finally {
    busyId.value = null;
  }
}

async function toggleToolDisabled(srv: UserMcpServer, tool: McpToolSchema) {
  const next = new Set(srv.disabled_tools);
  if (next.has(tool.name)) next.delete(tool.name);
  else next.add(tool.name);
  busyId.value = srv.id;
  try {
    const updated = await api.patch<UserMcpServer>(`/mcp-servers/${srv.id}`, {
      disabled_tools: Array.from(next),
    });
    servers.value = servers.value.map((s) => (s.id === updated.id ? updated : s));
  } catch (e) {
    error.value = extractError(e, "更新工具启用状态失败");
  } finally {
    busyId.value = null;
  }
}

async function toggleToolHitl(srv: UserMcpServer, tool: McpToolSchema) {
  const next = new Set(srv.hitl_tools);
  if (next.has(tool.name)) next.delete(tool.name);
  else next.add(tool.name);
  busyId.value = srv.id;
  try {
    const updated = await api.patch<UserMcpServer>(`/mcp-servers/${srv.id}`, {
      hitl_tools: Array.from(next),
    });
    servers.value = servers.value.map((s) => (s.id === updated.id ? updated : s));
  } catch (e) {
    error.value = extractError(e, "更新工具审批策略失败");
  } finally {
    busyId.value = null;
  }
}

async function confirmDelete() {
  if (!deleteTarget.value) return;
  deleting.value = true;
  try {
    await api.delete(`/mcp-servers/${deleteTarget.value.id}`);
    servers.value = servers.value.filter((s) => s.id !== deleteTarget.value?.id);
    feedback.value = `已删除外部 MCP「${deleteTarget.value.name}」`;
    deleteTarget.value = null;
  } catch (e) {
    error.value = extractError(e, "删除 MCP 服务失败");
  } finally {
    deleting.value = false;
  }
}

function statusBadge(status: string): { label: string; tone: "green" | "gray" | "brand" } {
  if (status === "connected") return { label: "已连接", tone: "green" };
  if (status === "failed") return { label: "连接失败", tone: "brand" };
  return { label: "已配置", tone: "gray" };
}

onMounted(() => {
  void fetchServers();
});
</script>

<template>
  <div class="space-y-4">
    <div class="flex flex-wrap items-center justify-between gap-3 rounded-[24px] bg-sidebar p-5 dark:bg-surface">
      <div class="min-w-0">
        <p class="text-[14px] font-semibold text-fg">外部 Remote MCP 服务</p>
        <p class="mt-0.5 text-[12.5px] text-fg-muted">
          安全挂载外部 HTTP/SSE MCP 工具（支持 SSRF 防护、加密凭据存储与单工具人工审批策略）。本地 stdio 服务请使用桌面端 OpenCode。
        </p>
      </div>
      <div class="flex flex-wrap items-center gap-2">
        <BaseButton
          size="sm"
          variant="soft"
          rounded="full"
          @click="jsonError = null; jsonModalOpen = true"
        >
          粘贴 JSON 导入
        </BaseButton>
        <BaseButton size="sm" rounded="full" @click="openCreateModal">
          <AppIcon name="plus" class="h-4 w-4" :stroke-width="2" />
          接入 Remote MCP
        </BaseButton>
      </div>
    </div>

    <!-- Recommended Zero-OAuth MCP Template Gallery -->
    <div v-if="templates.length > 0" class="rounded-[24px] bg-sidebar p-5 dark:bg-surface">
      <div class="flex items-center justify-between gap-2">
        <div>
          <p class="text-[13.5px] font-semibold text-fg">精选免 OAuth MCP 模板（一键接入）</p>
          <p class="mt-0.5 text-[12px] text-fg-muted">点击模板自动填充地址与协议，仅需填入 API Key（部分完全免密钥）</p>
        </div>
        <button
          type="button"
          class="text-[12px] text-fg-muted hover:text-fg"
          @click="templatesExpanded = !templatesExpanded"
        >
          {{ templatesExpanded ? "收起" : "展开" }}
        </button>
      </div>
      <div v-if="templatesExpanded" class="mt-3 grid grid-cols-1 gap-2.5 sm:grid-cols-2">
        <div
          v-for="tpl in templates"
          :key="tpl.id"
          class="flex flex-col justify-between rounded-2xl bg-canvas p-3.5 transition-colors hover:bg-hover dark:bg-sidebar"
        >
          <div>
            <div class="flex items-center justify-between gap-2">
              <span class="text-[13.5px] font-semibold text-fg">{{ tpl.name }}</span>
              <BaseBadge tone="gray">{{ tpl.category }}</BaseBadge>
            </div>
            <p class="mt-1 text-[12px] leading-relaxed text-fg-muted">{{ tpl.description }}</p>
          </div>
          <div class="mt-3 flex items-center justify-between gap-2">
            <span class="truncate text-[11.5px] text-fg-faint">
              {{ tpl.auth_type === "none" ? "免密钥" : "仅需 API Key" }} · {{ tpl.transport }}
            </span>
            <BaseButton size="sm" variant="soft" rounded="full" @click="applyTemplate(tpl)">
              使用模板
            </BaseButton>
          </div>
        </div>
      </div>
    </div>

    <FormError v-if="error" :message="error" />
    <div v-if="feedback" class="rounded-2xl bg-success-weak px-4 py-2.5 text-[13px] text-success">
      {{ feedback }}
    </div>

    <div v-if="loading" class="flex items-center justify-center py-12">
      <Spinner />
    </div>

    <div
      v-else-if="servers.length === 0"
      class="rounded-[24px] bg-sidebar px-6 py-10 text-center dark:bg-surface"
    >
      <p class="text-[14.5px] font-medium text-fg">尚未接入任何外部 Remote MCP</p>
      <p class="mt-1 text-[13px] text-fg-muted">
        点击右上角「接入 Remote MCP」，即可为云端对话扩展 GitHub、Notion、Linear 等外部服务工具。
      </p>
    </div>

    <div v-else class="space-y-3">
      <div
        v-for="srv in servers"
        :key="srv.id"
        class="rounded-[24px] bg-sidebar p-5 transition-colors dark:bg-surface"
      >
        <div class="flex flex-wrap items-start justify-between gap-3">
          <div class="min-w-0 flex-1">
            <div class="flex flex-wrap items-center gap-2">
              <span class="text-[15px] font-semibold text-fg">{{ srv.name }}</span>
              <span class="rounded-lg bg-canvas px-2 py-0.5 font-mono text-[11.5px] text-fg-muted">
                ext_{{ srv.slug }}__*
              </span>
              <BaseBadge :tone="statusBadge(srv.last_status).tone">
                {{ statusBadge(srv.last_status).label }}
              </BaseBadge>
              <BaseBadge v-if="!srv.enabled" tone="gray">已停用</BaseBadge>
            </div>
            <p class="mt-1 truncate font-mono text-[12px] text-fg-faint">{{ srv.url }}</p>
            <p v-if="srv.description" class="mt-1 text-[13px] text-fg-muted">{{ srv.description }}</p>
            <div class="mt-2 flex flex-wrap items-center gap-3 text-[12px] text-fg-faint">
              <span>传输：{{ srv.transport }}</span>
              <span>工具：{{ srv.tools.length }} 个</span>
              <span v-if="srv.credential_hint">凭据：{{ srv.credential_hint }}</span>
            </div>
            <p v-if="srv.last_error" class="mt-1.5 text-[12.5px] text-danger">
              最近错误：{{ srv.last_error }}
            </p>
          </div>

          <div class="flex flex-wrap items-center gap-2">
            <BaseButton
              size="sm"
              variant="soft"
              rounded="full"
              :disabled="busyId === srv.id"
              @click="syncServer(srv)"
            >
              同步工具
            </BaseButton>
            <BaseButton
              size="sm"
              variant="soft"
              rounded="full"
              :disabled="busyId === srv.id"
              @click="toggleServerEnabled(srv)"
            >
              {{ srv.enabled ? "停用" : "启用" }}
            </BaseButton>
            <BaseButton size="sm" variant="ghost" rounded="full" @click="openEditModal(srv)">
              编辑
            </BaseButton>
            <BaseButton size="sm" variant="ghost" rounded="full" @click="deleteTarget = srv">
              删除
            </BaseButton>
          </div>
        </div>

        <div v-if="srv.tools.length > 0" class="mt-3 border-t border-line pt-3">
          <button
            type="button"
            class="flex items-center gap-1.5 text-[12.5px] font-medium text-fg-muted hover:text-fg"
            @click="expandedIds[srv.id] = !expandedIds[srv.id]"
          >
            <AppIcon
              :name="expandedIds[srv.id] ? 'chevron-down' : 'chevron-right'"
              class="h-3.5 w-3.5"
              :stroke-width="2"
            />
            {{ expandedIds[srv.id] ? "收起工具权限明细" : `展开工具权限明细 (${srv.tools.length})` }}
          </button>

          <div v-if="expandedIds[srv.id]" class="mt-2.5 space-y-2">
            <div
              v-for="tool in srv.tools"
              :key="tool.name"
              class="flex flex-wrap items-center justify-between gap-2 rounded-2xl bg-canvas px-3.5 py-2.5"
            >
              <div class="min-w-0 flex-1">
                <div class="flex flex-wrap items-center gap-1.5">
                  <span class="font-mono text-[12.5px] font-medium text-fg">{{ tool.name }}</span>
                  <BaseBadge v-if="tool.read_only_hint" tone="green">只读</BaseBadge>
                  <BaseBadge v-if="tool.destructive_hint" tone="brand">高风险</BaseBadge>
                </div>
                <p v-if="tool.description" class="mt-0.5 line-clamp-2 text-[12px] text-fg-muted">
                  {{ tool.description }}
                </p>
              </div>
              <div class="flex items-center gap-3 text-[12px]">
                <label class="flex cursor-pointer items-center gap-1.5 text-fg-muted">
                  <input
                    type="checkbox"
                    :checked="!srv.disabled_tools.includes(tool.name)"
                    :disabled="busyId === srv.id"
                    @change="toggleToolDisabled(srv, tool)"
                  />
                  启用
                </label>
                <label class="flex cursor-pointer items-center gap-1.5 text-fg-muted">
                  <input
                    type="checkbox"
                    :checked="srv.hitl_tools.includes(tool.name)"
                    :disabled="busyId === srv.id"
                    @change="toggleToolHitl(srv, tool)"
                  />
                  需人工审批
                </label>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- Add/Edit Modal -->
    <BaseModal
      :open="modalOpen"
      :title="editingId ? '编辑 Remote MCP 服务' : '接入 Remote MCP 服务'"
      width="36rem"
      @close="modalOpen = false"
    >
      <div class="space-y-3.5 text-[13px]">
        <div class="grid gap-3 sm:grid-cols-2">
          <label class="block">
            <span class="mb-1 block font-medium text-fg-muted">服务名称 *</span>
            <input
              v-model="formName"
              type="text"
              placeholder="例如 GitHub MCP"
              class="focus-ring w-full rounded-xl bg-surface px-3 py-2 text-fg outline-none"
            />
          </label>
          <label class="block">
            <span class="mb-1 block font-medium text-fg-muted">Slug 标识（可选，用于工具前缀）</span>
            <input
              v-model="formSlug"
              type="text"
              :disabled="!!editingId"
              placeholder="例如 github"
              class="focus-ring w-full rounded-xl bg-surface px-3 py-2 font-mono text-fg outline-none disabled:opacity-60"
            />
          </label>
        </div>

        <div class="grid gap-3 sm:grid-cols-3">
          <label class="block sm:col-span-2">
            <span class="mb-1 block font-medium text-fg-muted">远程端点 URL *</span>
            <input
              v-model="formUrl"
              type="url"
              placeholder="https://mcp.example.com/mcp"
              class="focus-ring w-full rounded-xl bg-surface px-3 py-2 font-mono text-fg outline-none"
            />
          </label>
          <label class="block">
            <span class="mb-1 block font-medium text-fg-muted">传输协议</span>
            <select
              v-model="formTransport"
              class="focus-ring w-full rounded-xl bg-surface px-3 py-2 text-fg outline-none"
            >
              <option value="streamable_http">Streamable HTTP</option>
              <option value="sse">SSE</option>
            </select>
          </label>
        </div>

        <label class="block">
          <span class="mb-1 block font-medium text-fg-muted">描述（可选）</span>
          <input
            v-model="formDesc"
            type="text"
            placeholder="说明该 MCP 提供的业务能力"
            class="focus-ring w-full rounded-xl bg-surface px-3 py-2 text-fg outline-none"
          />
        </label>

        <div>
          <span class="mb-1 block font-medium text-fg-muted">鉴权方式</span>
          <div class="grid grid-cols-3 gap-2">
            <button
              v-for="opt in [
                { k: 'none', l: '无鉴权' },
                { k: 'bearer', l: 'Bearer Token' },
                { k: 'headers', l: '自定义 Headers' },
              ]"
              :key="opt.k"
              type="button"
              class="rounded-xl px-3 py-2 text-[12.5px] font-medium transition-colors"
              :class="formAuthType === opt.k ? 'bg-active text-fg' : 'bg-surface text-fg-muted hover:text-fg'"
              @click="formAuthType = opt.k as any"
            >
              {{ opt.l }}
            </button>
          </div>
        </div>

        <label v-if="formAuthType === 'bearer'" class="block">
          <span class="mb-1 block font-medium text-fg-muted">
            Bearer Token {{ editingId ? "（留空则保留原凭据）" : "*" }}
          </span>
          <input
            v-model="formToken"
            type="password"
            placeholder="sk-..."
            class="focus-ring w-full rounded-xl bg-surface px-3 py-2 font-mono text-fg outline-none"
          />
        </label>

        <label v-if="formAuthType === 'headers'" class="block">
          <span class="mb-1 block font-medium text-fg-muted">
            自定义 Headers（每行 `Header: Value`{{ editingId ? "，留空保留原凭据" : "" }}）
          </span>
          <textarea
            v-model="formHeadersRaw"
            rows="3"
            placeholder="X-Api-Key: your-key"
            class="focus-ring w-full rounded-xl bg-surface px-3 py-2 font-mono text-fg outline-none"
          />
        </label>

        <label class="flex cursor-pointer items-center gap-2 text-fg-muted">
          <input v-model="formEnabled" type="checkbox" />
          保存后立即在对话中启用
        </label>

        <div v-if="probeResult" class="rounded-2xl bg-surface p-3 text-[12.5px]">
          <p v-if="probeResult.ok" class="font-medium text-success">
            连接成功，发现 {{ probeResult.tools.length }} 个工具：
            {{ probeResult.tools.slice(0, 6).map((t) => t.name).join("、") }}
            {{ probeResult.tools.length > 6 ? "…" : "" }}
          </p>
          <p v-else class="text-danger">连接失败：{{ probeResult.error || "未知错误" }}</p>
        </div>

        <div v-if="activeTemplateHint" class="rounded-2xl bg-canvas px-3.5 py-2.5 text-[12px] text-fg-muted">
          {{ activeTemplateHint }}
        </div>

        <FormError v-if="formError" :message="formError" />
      </div>

      <template #footer>
        <BaseButton
          variant="soft"
          rounded="full"
          :loading="probing"
          :disabled="saving || !formUrl.trim()"
          @click="testConnection"
        >
          测试连接
        </BaseButton>
        <BaseButton variant="ghost" rounded="full" :disabled="saving" @click="modalOpen = false">
          取消
        </BaseButton>
        <BaseButton
          rounded="full"
          :loading="saving"
          :disabled="!formName.trim() || !formUrl.trim()"
          @click="saveServer"
        >
          保存
        </BaseButton>
      </template>
    </BaseModal>

    <!-- JSON Quick Import Modal -->
    <BaseModal :open="jsonModalOpen" title="粘贴 JSON 一键导入 MCP" @close="jsonModalOpen = false">
      <div class="space-y-3">
        <p class="text-[12.5px] leading-relaxed text-fg-muted">
          直接粘贴 Claude Desktop / Cursor / Windsurf 风格的 <code class="font-mono">mcpServers</code> JSON 配置片段（仅支持远程 HTTP/SSE URL，自动识别 Bearer Token 与 Headers）。
        </p>
        <textarea
          v-model="jsonRawInput"
          rows="8"
          placeholder='{
  "mcpServers": {
    "context7": {
      "url": "https://mcp.context7.com/mcp"
    }
  }
}'
          class="w-full rounded-2xl bg-surface p-3 font-mono text-[12.5px] text-fg outline-none ring-1 ring-border focus:ring-brand"
        />
        <FormError v-if="jsonError" :message="jsonError" />
      </div>
      <template #footer>
        <BaseButton variant="ghost" rounded="full" :disabled="jsonImporting" @click="jsonModalOpen = false">
          取消
        </BaseButton>
        <BaseButton rounded="full" :loading="jsonImporting" :disabled="!jsonRawInput.trim()" @click="importFromJson">
          解析并导入
        </BaseButton>
      </template>
    </BaseModal>

    <!-- Delete Confirmation Modal -->
    <BaseModal :open="!!deleteTarget" title="删除外部 MCP 服务" @close="deleteTarget = null">
      <p class="text-[14px] text-fg-muted">
        确定要删除外部 MCP「{{ deleteTarget?.name }}」吗？删除后该服务的所有加密凭据与工具策略将被永久清除。
      </p>
      <template #footer>
        <BaseButton variant="soft" rounded="full" :disabled="deleting" @click="deleteTarget = null">
          取消
        </BaseButton>
        <BaseButton variant="danger" rounded="full" :loading="deleting" @click="confirmDelete">
          确认删除
        </BaseButton>
      </template>
    </BaseModal>
  </div>
</template>
