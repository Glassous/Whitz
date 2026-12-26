import { defineStore } from "pinia";
import { ref } from "vue";
import { api, getUserStorageKey } from "../api/client";
import { streamSSEGet } from "../api/sse";
import { useAuthStore } from "./auth";
import { useCanvasStore } from "./canvas";
import { useChatStore } from "./chat";
import { sortConversations, useConversationsStore } from "./conversations";
import { useFilesStore } from "./files";
import { useModelsStore } from "./models";
import { usePostsStore } from "./posts";
import { useSchedulesStore } from "./schedules";

/**
 * Per-user multi-device real-time sync stream (`GET /api/events/stream`).
 * Keeps sidebar running indicators, conversation titles/pins/deletes, HITL control resolution,
 * library indexing updates, and idle-tab auto-attach to newly started runs converged in real time.
 */
export const useRealtimeStore = defineStore("realtime", () => {
  const connected = ref(false);
  const libraryVersion = ref(0);
  const uiUpdate = ref<{messageId?: string; conversationId?: string}>({});
  const proactiveUnreadCount = ref(0);
  const recentProactiveEvents = new Set<string>();
  const proactiveToast = ref<{
    event_id?: string;
    conversation_id: string;
    topic: string;
    theme?: string;
    emoji?: string;
    title?: string;
    summary: string;
    at: number;
  } | null>(null);
  let controller: AbortController | null = null;
  let running = false;
  let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  let runFinishedSyncTimer: ReturnType<typeof setTimeout> | null = null;
  let backoffMs = 1000;

  function clearRunFinishedSyncTimer() {
    if (runFinishedSyncTimer) {
      clearTimeout(runFinishedSyncTimer);
      runFinishedSyncTimer = null;
    }
  }

  function scheduleReconnect() {
    if (!running) return;
    if (reconnectTimer) clearTimeout(reconnectTimer);
    const delay = Math.min(backoffMs, 15_000);
    backoffMs = Math.min(backoffMs * 2, 15_000);
    reconnectTimer = setTimeout(() => {
      reconnectTimer = null;
      if (running) void pump();
    }, delay);
  }

  function handleSyncEvent(event: string, d: Record<string, any>) {
    const convs = useConversationsStore();
    const chat = useChatStore();
    const filesStore = useFilesStore();

    if (event === "ui.updated" || event === "conversation.run_updated" || event === "sync.connected") {
      uiUpdate.value = { messageId: event === "ui.updated" ? d.message_id : undefined, conversationId: d.conversation_id };
    }

    if (event === "sync.connected") {
      connected.value = true;
      backoffMs = 1000;
      void refreshProactiveUnread();
      return;
    }

    if (event === "user.settings_updated") {
      void useAuthStore().refreshUser().catch(() => {
        // Settings are fetched again when the user next opens the page.
      });
      return;
    }

    if (event === "user.preferences_updated") {
      const auth = useAuthStore();
      const modelsStore = useModelsStore();
      const nextModelId = typeof d.preferred_model_id === "string" && d.preferred_model_id ? d.preferred_model_id : null;
      const nextImageModelId =
        typeof d.preferred_image_model_id === "string" && d.preferred_image_model_id
          ? d.preferred_image_model_id
          : null;
      if (auth.user) {
        auth.user = {
          ...auth.user,
          preferred_model_id: nextModelId,
          preferred_image_model_id: nextImageModelId,
        };
        try {
          localStorage.setItem(getUserStorageKey(), JSON.stringify(auth.user));
        } catch {
          /* ignore */
        }
      }
      modelsStore.syncFromServer(nextModelId);
      return;
    }

    if (event === "conversation.run_updated") {
      const cid = typeof d.conversation_id === "string" ? d.conversation_id : null;
      if (!cid) return;
      const runId = typeof d.active_run_id === "string" ? d.active_run_id : null;
      const runStatus = typeof d.active_run_status === "string" ? d.active_run_status : null;
      const pendingCtrl = d.pending_control ?? null;

      // Update sidebar conversation status immediately across all tabs/devices
      const item = convs.conversations.find((c) => c.id === cid);
      if (item) {
        item.active_run_id = runId;
        item.active_run_status = runStatus;
        item.pending_control = pendingCtrl;
      }
      if (convs.current?.id === cid) {
        convs.current.active_run_id = runId;
        convs.current.active_run_status = runStatus;
        convs.current.pending_control = pendingCtrl;
      }

      // If this device is currently viewing this conversation:
      if (chat.convId === cid) {
        // A queued successor can start before this tab receives the previous terminal event.
        const previous = chat.activeRunId;
        const successor = previous && previous !== "pending" && previous !== runId;
        if (runId && runId !== "pending" && (!chat.streaming || successor)) {
          clearRunFinishedSyncTimer();
          // Another device started a run on the conversation we're viewing -> refresh messages & attach live!
          void convs.open(cid).then((detail) => {
            if (chat.convId === cid && (!chat.streaming || (successor && chat.activeRunId === previous))) {
              chat.loadFromConversation(detail);
            }
          });
        } else if (!runId && chat.streaming && chat.activeRunId) {
          // Debounce 600ms so local SSE `run.completed` wins cleanly without racing into a full reload
          clearRunFinishedSyncTimer();
          const expectedRunId = chat.activeRunId;
          runFinishedSyncTimer = setTimeout(() => {
            runFinishedSyncTimer = null;
            if (chat.convId !== cid || !chat.streaming || chat.activeRunId !== expectedRunId) return;
            void convs.open(cid).then((detail) => {
              if (chat.convId === cid && chat.streaming && !detail.active_run_id) {
                chat.loadFromConversation(detail);
              }
            });
          }, 600);
        }
      }
      return;
    }

    if (event === "control.resolved") {
      const cid = typeof d.conversation_id === "string" ? d.conversation_id : null;
      if (cid && chat.convId === cid) {
        chat.clearPendingControlFromSync();
      }
      return;
    }

    if (event === "message.reaction_updated") {
      const cid = typeof d.conversation_id === "string" ? d.conversation_id : null;
      const mid = typeof d.message_id === "string" ? d.message_id : null;
      if (cid && chat.convId === cid && mid && Array.isArray(d.reactions)) {
        chat.applyMessageReactions(mid, d.reactions);
      }
      return;
    }

    if (event === "canvas.created" || event === "canvas.updated") {
      const canvasStore = useCanvasStore();
      canvasStore.handleRealtimeCanvasEvent(event, d, chat.convId);
      return;
    }

    if (event === "proactive.unread_updated") {
      const next = Number(d.count ?? 0);
      proactiveUnreadCount.value = Number.isFinite(next) ? Math.max(0, next) : 0;
      return;
    }

    if (event === "proactive.message") {
      if (typeof d.event_id === "string" && d.event_id) {
        if (recentProactiveEvents.has(d.event_id)) return;
        recentProactiveEvents.add(d.event_id);
        if (recentProactiveEvents.size > 128) recentProactiveEvents.delete(recentProactiveEvents.values().next().value!);
      }
      const cid = typeof d.conversation_id === "string" ? d.conversation_id : "";
      const topic = typeof d.topic === "string" ? d.topic : "checkin";
      const summary = typeof d.summary === "string" ? d.summary : "助理发来一条新消息";
      proactiveToast.value = {
        event_id: typeof d.event_id === "string" ? d.event_id : undefined,
        conversation_id: cid,
        topic,
        theme: typeof d.theme === "string" ? d.theme : undefined,
        emoji: typeof d.emoji === "string" ? d.emoji : undefined,
        title: typeof d.title === "string" ? d.title : undefined,
        summary,
        at: Date.now(),
      };
      if (cid && chat.convId === cid && !chat.streaming) {
        void convs.open(cid).then((detail) => {
          if (chat.convId === cid && !chat.streaming) {
            chat.loadFromConversation(detail);
          }
        });
      }
      void refreshProactiveUnread();
      return;
    }

    if (event === "conversation.updated") {
      const cid = typeof d.conversation_id === "string" ? d.conversation_id : null;
      const action = typeof d.action === "string" ? d.action : "";
      if (action === "deleted" && cid) {
        convs.conversations = convs.conversations.filter((c) => c.id !== cid);
      } else if (action === "created" && cid && !convs.conversations.some((c) => c.id === cid)) {
        void convs.fetchList();
      } else if (typeof d.title === "string" && cid) {
        convs.applyTitle(cid, d.title);
        if (typeof d.is_pinned === "boolean") {
          const idx = convs.conversations.findIndex((c) => c.id === cid);
          if (idx >= 0) {
            const next = [...convs.conversations];
            next[idx] = {
              ...next[idx],
              is_pinned: d.is_pinned,
              pinned_at: typeof d.pinned_at === "string" ? d.pinned_at : null,
            };
            convs.conversations = sortConversations(next);
          }
        }
      } else {
        void convs.fetchList();
      }
      return;
    }

    if (event === "library.updated") {
      libraryVersion.value += 1;
      const fileId = typeof d.file_id === "string" ? d.file_id : null;
      const action = typeof d.action === "string" ? d.action : "";
      const targetConvId = typeof d.conversation_id === "string" ? d.conversation_id : null;
      if (action === "deleted" && fileId) {
        filesStore.removeLocalFile(fileId);
      } else if (action === "detached" && fileId) {
        if (filesStore.listScope === "conversation" && (!targetConvId || targetConvId === filesStore.convId)) {
          filesStore.removeLocalFile(fileId);
        }
      } else if (action === "indexed" && fileId) {
        filesStore.patchLocalIndexStatus(
          fileId,
          typeof d.index_status === "string" ? d.index_status : "ready",
          typeof d.indexed_chunks === "number" ? d.indexed_chunks : undefined,
        );
      } else if (
        (action === "added" || action === "updated" || action === "renamed") &&
        filesStore.convId &&
        (filesStore.listScope === "all" || !targetConvId || targetConvId === filesStore.convId)
      ) {
        void filesStore.load(filesStore.convId, filesStore.listScope);
      }
      return;
    }

    if (event === "context_state.updated") {
      const cid = typeof d.conversation_id === "string" ? d.conversation_id : null;
      if (!cid || cid === chat.convId) {
        chat.contextStateVersion += 1;
      }
      return;
    }

    if (event === "schedule.updated") {
      const schedules = useSchedulesStore();
      const action = typeof d.action === "string" ? d.action : "";
      if (action === "deleted" && typeof d.task_id === "string") {
        schedules.removeLocalTask(d.task_id);
      } else if (d.task && typeof d.task === "object") {
        schedules.upsertLocalTask(d.task);
      }
      return;
    }

    if (event === "schedule.run_updated") {
      const schedules = useSchedulesStore();
      if (d.task && typeof d.task === "object") {
        schedules.upsertLocalTask(d.task);
      }
      if (typeof d.task_id === "string" && d.run && typeof d.run === "object") {
        schedules.upsertLocalRun(d.task_id, d.run);
      }
      return;
    }

    if (event === "schedule.pending_updated") {
      const schedules = useSchedulesStore();
      const action = typeof d.action === "string" ? d.action : "";
      if (action === "created" && d.proposal && typeof d.proposal === "object") {
        const exists = schedules.pending.some((p) => p.id === d.proposal.id);
        if (!exists) schedules.pending = [...schedules.pending, d.proposal];
      } else if ((action === "approved" || action === "rejected") && typeof d.proposal_id === "string") {
        schedules.pending = schedules.pending.filter((p) => p.id !== d.proposal_id);
        chat.pendingSchedules = chat.pendingSchedules.filter((p) => p.id !== d.proposal_id);
      }
      return;
    }

    if (event === "post.created") {
      const posts = usePostsStore();
      posts.hasUnread = true;
      void posts.fetchFeed(true);
      return;
    }

    if (event === "post.updated") {
      const posts = usePostsStore();
      posts.applyRealtimeUpdate(d);
      posts.hasUnread = true;
      return;
    }

    if (event === "post.comment_created") {
      const posts = usePostsStore();
      const postId = typeof d.post_id === "string" ? d.post_id : null;
      if (postId && d.comment && typeof d.comment === "object") {
        posts.appendComment(
          postId,
          d.comment,
          typeof d.liked_comment_id === "string" ? d.liked_comment_id : null,
        );
        if (d.comment.author_type === "ai") {
          posts.hasUnread = true;
        }
      }
      return;
    }
  }

  async function pump() {
    if (!running) return;
    controller?.abort();
    const ac = new AbortController();
    controller = ac;
    try {
      // User sync stream pings every 15s -> 55s idle timeout catches dead sockets cleanly
      for await (const ev of streamSSEGet("/events/stream", ac.signal, {}, 55_000)) {
        if (!running || ac.signal.aborted) break;
        handleSyncEvent(ev.event, ev.data as Record<string, any>);
      }
    } catch (e: any) {
      if (e?.name === "AbortError" || !running) return;
      // Stop reconnecting on 401/403 (auth store handles logout)
      if (e?.status === 401 || e?.status === 403) {
        stop();
        return;
      }
    } finally {
      connected.value = false;
      if (controller === ac) controller = null;
      if (running) scheduleReconnect();
    }
  }

  function start() {
    if (running) return;
    running = true;
    backoffMs = 1000;
    void pump();
  }

  function stop() {
    recentProactiveEvents.clear();
    proactiveToast.value = null;
    proactiveUnreadCount.value = 0;
    running = false;
    connected.value = false;
    clearRunFinishedSyncTimer();
    if (reconnectTimer) {
      clearTimeout(reconnectTimer);
      reconnectTimer = null;
    }
    controller?.abort();
    controller = null;
  }

  async function refreshProactiveUnread() {
    try {
      const res = await api.get<{ count: number }>("/proactive/unread");
      proactiveUnreadCount.value = Math.max(0, Number(res?.count ?? 0));
    } catch {
      /* ignore */
    }
  }

  async function markProactiveOpened(eventId: string | undefined) {
    if (!eventId) return;
    try {
      const res = await api.post<{ unread_count: number }>(`/proactive/events/${eventId}/open`);
      proactiveUnreadCount.value = Math.max(0, Number(res?.unread_count ?? 0));
    } catch {
      /* ignore */
    }
  }

  async function markAllProactiveRead() {
    if (proactiveUnreadCount.value <= 0) return;
    proactiveUnreadCount.value = 0;
    try {
      await api.post("/proactive/events/mark-all-read");
    } catch {
      void refreshProactiveUnread();
    }
  }

  function dismissProactiveToast() {
    proactiveToast.value = null;
  }

  return {
    connected,
    uiUpdate,
    libraryVersion,
    proactiveUnreadCount,
    proactiveToast,
    refreshProactiveUnread,
    markProactiveOpened,
    markAllProactiveRead,
    dismissProactiveToast,
    start,
    stop,
  };
});
