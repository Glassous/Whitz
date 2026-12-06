from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from langchain_core.messages import BaseMessage, HumanMessage

logger = logging.getLogger("whitz.agent.kv_prefix")

_WEEKDAYS_ZH = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")
_KV_SESSION_KEY_PREFIX = "whitz:kv_session:"
_KV_SESSION_TTL_SECONDS = 7 * 86400

MISSING_SECTION_SEMANTICS_RULE = (
    "5. 状态增量与缺段语义规范（KV Context Sync）：\n"
    "   - 会话初始化块（`<user_context>` / `<history_summary>` / `<context>`）给出了初始工作台状态；"
    "后续轮次仅在末尾 `<context_update>` 中追加发生变更的模块或行级增量（`<added>` / `<removed>`）。\n"
    "   - 若最新 `<context_update>` 中未出现某个模块，代表该模块**保持上一已知状态完全不变**，严禁将其误判为已清空；\n"
    "   - 仅当显式出现 `cleared=\"true\"` 或空标签（如 `<attachments cleared=\"true\"/>`）时，才代表该模块已被清空。"
)


def format_sent_at(
    dt: datetime | str | None = None,
    tz_name: str | None = None,
) -> str:
    """Format a timestamp with minute-level granularity and timezone for message-level `<sent_at>` tags."""
    cleaned = (tz_name or "").strip() or "Asia/Shanghai"
    try:
        tz: Any = ZoneInfo(cleaned)
    except (ZoneInfoNotFoundError, ValueError):
        cleaned = "Asia/Shanghai"
        try:
            tz = ZoneInfo(cleaned)
        except (ZoneInfoNotFoundError, ValueError):
            tz = timezone(timedelta(hours=8))

    parsed_dt: datetime | None = None
    if isinstance(dt, datetime):
        parsed_dt = dt
    elif isinstance(dt, str) and dt.strip():
        raw = dt.strip()
        # Support already-formatted strings like "2026-12-06 00:05（周日，Asia/Shanghai）"
        if "（" in raw and len(raw) >= 16 and raw[4] == "-" and raw[7] == "-":
            return f"<sent_at>{raw}</sent_at>"
        try:
            parsed_dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            parsed_dt = None

    if parsed_dt is None:
        parsed_dt = datetime.now(tz)
    elif parsed_dt.tzinfo is None:
        parsed_dt = parsed_dt.replace(tzinfo=timezone.utc).astimezone(tz)
    else:
        parsed_dt = parsed_dt.astimezone(tz)

    weekday = _WEEKDAYS_ZH[parsed_dt.weekday()]
    return f"<sent_at>{parsed_dt.strftime('%Y-%m-%d %H:%M')}（{weekday}，{cleaned}）</sent_at>"


def prepend_sent_at_to_message(msg: HumanMessage, sent_at_tag: str) -> HumanMessage:
    """Attach `<sent_at>...</sent_at>` prefix to a HumanMessage without mutating ephemeral media observations."""
    if not sent_at_tag:
        return msg
    add_kw = dict(getattr(msg, "additional_kwargs", None) or {})
    if add_kw.get("whitz_ephemeral_media") or add_kw.get("whitz_kv_context_block"):
        return msg

    content = msg.content
    if isinstance(content, str):
        if content.startswith("<sent_at>"):
            return msg
        new_content: Any = f"{sent_at_tag}\n{content}" if content else sent_at_tag
    elif isinstance(content, list):
        blocks = list(content)
        placed = False
        for idx, b in enumerate(blocks):
            if isinstance(b, dict) and b.get("type") == "text":
                txt = str(b.get("text") or "")
                if txt.startswith("<sent_at>"):
                    return msg
                updated = dict(b)
                updated["text"] = f"{sent_at_tag}\n{txt}" if txt else sent_at_tag
                blocks[idx] = updated
                placed = True
                break
        if not placed:
            blocks.insert(0, {"type": "text", "text": sent_at_tag})
        new_content = blocks
    else:
        new_content = f"{sent_at_tag}\n{content or ''}"

    return HumanMessage(
        content=new_content,
        id=msg.id,
        name=msg.name,
        additional_kwargs=add_kw,
    )


def _canonical_attachment_line(att: dict[str, Any], delivery_map: dict[str, str]) -> tuple[str, str]:
    fid = str(att.get("file_id") or att.get("id") or "").strip()
    delivery_labels = {
        "native_image_url": "本轮原图已原生直传，请直接看图作答",
        "native_image_base64": "本轮原图已原生直传，请直接看图作答",
        "native_pdf_file": "本轮 PDF 已原生直传，请直接阅读作答",
        "inline_full": "本轮全文已直接注入消息中，无需重复调工具读取",
        "outline_rag": "本轮大文件·已提供大纲，请按需调用 read_workspace_file / rag_search_workspace 精读",
    }
    extra_parts: list[str] = []
    d_mode = delivery_map.get(fid)
    if d_mode and d_mode in delivery_labels:
        extra_parts.append(delivery_labels[d_mode])
    elif att.get("attached"):
        extra_parts.append("本轮附带")
    if att.get("index_status") and att.get("index_status") != "ready":
        extra_parts.append(f"index={att.get('index_status')}")
    if att.get("conversation_title") and att.get("scope") != "conversation":
        extra_parts.append(f"from_chat={att.get('conversation_title')}")
    if att.get("summary") and not d_mode:
        extra_parts.append(f"摘要=\"{str(att.get('summary'))[:80]}\"")
    elif att.get("qa_snippet") and not d_mode:
        extra_parts.append(f"qa=\"{att.get('qa_snippet')}\"")
    extra_str = (", " + ", ".join(extra_parts)) if extra_parts else ""
    line = (
        f"- `{att.get('filename', 'file')}` (file_id=`{fid}`, "
        f"category={att.get('category', 'unknown')}, mime={att.get('mime_type', '')}, "
        f"size={att.get('size_bytes', 0)}B, scope={att.get('scope', 'library')}{extra_str})"
    )
    return fid or str(att.get("filename", "file")), line


def _canonical_skills_map(
    skills: list[dict[str, Any]],
    requested_skills: set[str],
) -> dict[str, str]:
    out: dict[str, str] = {}
    for sk in sorted(skills, key=lambda x: str(x.get("name") or "")):
        name = str(sk.get("name") or "").strip()
        if not name:
            continue
        desc = str(sk.get("description") or "").strip()
        tag = " [本轮用户显式指定]" if name in requested_skills else ""
        out[name] = f"- `{name}`{tag}: {desc}"
    for rname in sorted(requested_skills):
        if rname and rname not in out:
            out[rname] = f"- `{rname}` [本轮用户显式指定]"
    return out


@dataclass
class ContextSnapshot:
    """Canonical representation of the workbench state currently visible in the LLM context."""

    user_context: dict[str, str] = field(default_factory=dict)
    history_summary: str = ""
    cross_chat_context: str = ""
    pinned_memories: str = ""
    memory_index: str = ""
    attachments: dict[str, str] = field(default_factory=dict)
    skills: dict[str, str] = field(default_factory=dict)
    rag_scope_mode: str = "all"
    instructions: str = ""
    external_mcp_summary: list[str] = field(default_factory=list)
    allow_hitl: bool = True
    conversation_id: str = ""
    conversation_kind: str = "side"
    diff_count_since_refresh: int = 0
    bytes_since_refresh: int = 0

    @classmethod
    def from_state(cls, state: dict[str, Any], cfg: dict[str, Any]) -> ContextSnapshot:
        is_main = str(state.get("conversation_kind") or cfg.get("conversation_kind") or "side") == "main"
        tz_name = str(state.get("timezone") or cfg.get("timezone") or "Asia/Shanghai").strip() or "Asia/Shanghai"
        mem_enabled = bool(state.get("memory_enabled", True))
        mem_write = mem_enabled and bool(state.get("memory_write_enabled", cfg.get("memory_write_enabled", True)))
        mem_confirm = bool(state.get("memory_require_confirm", False))
        if not mem_enabled:
            mem_mode = "disabled"
        elif not mem_write:
            mem_mode = "readonly"
        elif mem_confirm:
            mem_mode = "propose"
        else:
            mem_mode = "readwrite"

        user_ctx = {
            "timezone": tz_name,
            "conversation_kind": "main" if is_main else "side",
            "memory_mode": mem_mode,
            "persona": str(state.get("persona") or "").strip(),
            "profile_context": str(state.get("profile_context") or "").strip(),
        }

        delivery_map = dict(state.get("attachment_delivery_map") or {})
        att_map: dict[str, str] = {}
        for att in list(state.get("attachments") or []):
            if isinstance(att, dict):
                fid, line = _canonical_attachment_line(att, delivery_map)
                att_map[fid] = line
        att_map = dict(sorted(att_map.items()))

        requested_skills = set(str(s) for s in (state.get("requested_skills") or []))
        skills_map = _canonical_skills_map(list(state.get("skills") or []), requested_skills)

        rag_scope_raw = state.get("rag_scope") or cfg.get("rag_scope") or {}
        rag_mode = str(rag_scope_raw.get("mode") or "all") if isinstance(rag_scope_raw, dict) else "all"

        ext_lines: list[str] = []
        for srv in sorted(
            list(state.get("external_mcp_summary") or cfg.get("external_mcp_summary") or []),
            key=lambda x: str(x.get("slug") or x.get("name") or ""),
        )[:10]:
            ext_lines.append(
                f"- `{srv.get('name') or srv.get('slug')}` (`slug={srv.get('slug')}`, 工具数={srv.get('tool_count', 0)})"
            )

        return cls(
            user_context=user_ctx,
            history_summary=str(state.get("rolling_summary") or "").strip(),
            cross_chat_context=str(state.get("cross_chat_context") or "").strip() if is_main else "",
            pinned_memories=(str(state.get("pinned_memories") or "").strip() if mem_enabled else ""),
            memory_index=(str(state.get("memory_index") or "").strip() if mem_enabled else ""),
            attachments=att_map,
            skills=skills_map,
            rag_scope_mode=rag_mode,
            instructions=str(state.get("instructions") or "").strip(),
            external_mcp_summary=ext_lines,
            allow_hitl=bool(state.get("allow_hitl", cfg.get("allow_hitl", True))),
            conversation_id=str(state.get("conversation_id") or cfg.get("conversation_id") or "").strip(),
            conversation_kind="main" if is_main else "side",
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> ContextSnapshot | None:
        if not isinstance(data, dict):
            return None
        return cls(
            user_context=dict(data.get("user_context") or {}),
            history_summary=str(data.get("history_summary") or ""),
            cross_chat_context=str(data.get("cross_chat_context") or ""),
            pinned_memories=str(data.get("pinned_memories") or ""),
            memory_index=str(data.get("memory_index") or ""),
            attachments=dict(data.get("attachments") or {}),
            skills=dict(data.get("skills") or {}),
            rag_scope_mode=str(data.get("rag_scope_mode") or "all"),
            instructions=str(data.get("instructions") or ""),
            external_mcp_summary=list(data.get("external_mcp_summary") or []),
            allow_hitl=bool(data.get("allow_hitl", True)),
            conversation_id=str(data.get("conversation_id") or ""),
            conversation_kind=str(data.get("conversation_kind") or "side"),
            diff_count_since_refresh=int(data.get("diff_count_since_refresh") or 0),
            bytes_since_refresh=int(data.get("bytes_since_refresh") or 0),
        )

    def render_initial_context(self) -> str:
        """Render Layers 3-5 (<user_context>, <history_summary>, initial <context>) deterministically."""
        blocks: list[str] = []

        # Layer 3: <user_context>
        uc_lines = [
            f"- timezone: {self.user_context.get('timezone', 'Asia/Shanghai')}",
            f"- conversation_kind: {self.conversation_kind}",
            f"- memory_mode: {self.user_context.get('memory_mode', 'readwrite')}",
        ]
        if self.conversation_id:
            uc_lines.append(f"- conversation_id: `{self.conversation_id}`")
        if self.user_context.get("persona"):
            uc_lines.append(f"### 用户定制人设\n{self.user_context['persona']}")
        if self.user_context.get("profile_context"):
            uc_lines.append(f"### 用户授权档案上下文\n{self.user_context['profile_context']}")
        if self.pinned_memories:
            uc_lines.append(f"### 核心常驻记忆（L0）\n{self.pinned_memories}")
        if self.memory_index:
            uc_lines.append(f"### 记忆集目录索引\n{self.memory_index}")
        blocks.append("<user_context>\n" + "\n".join(uc_lines) + "\n</user_context>")

        # Layer 4: <history_summary>
        if self.history_summary or self.cross_chat_context:
            hs_parts: list[str] = []
            if self.history_summary:
                hs_parts.append(f"### 工作态与历史进展（L1）\n{self.history_summary}")
            if self.cross_chat_context:
                hs_parts.append(f"### 跨旁聊全局记忆\n{self.cross_chat_context}")
            blocks.append("<history_summary>\n" + "\n\n".join(hs_parts) + "\n</history_summary>")

        # Layer 5: initial <context>
        ctx_parts: list[str] = []
        if self.skills:
            ctx_parts.append("### 可用技能摘要\n" + "\n".join(self.skills.values()))
        if self.attachments:
            ctx_parts.append("### 资料库与附件文件清单\n" + "\n".join(self.attachments.values()))
        if self.rag_scope_mode == "files_only":
            ctx_parts.append("### 检索模式\n严选资料库模式（files_only）：仅基于已上传文档作答并附带 `[[cite:Sn]]`。")
        if not self.allow_hitl:
            ctx_parts.append("### 运行模式\n后台定时任务无人值守模式：禁止调用需要人工审批或追问的工具。")
        if self.external_mcp_summary:
            ctx_parts.append("### 已接入外部 MCP 工具\n" + "\n".join(self.external_mcp_summary))
        if self.instructions:
            ctx_parts.append(f"### 本轮附加说明\n{self.instructions}")

        if ctx_parts:
            blocks.append("<context>\n" + "\n\n".join(ctx_parts) + "\n</context>")
        else:
            blocks.append("<context/>")

        return "\n\n".join(blocks)

    def compute_delta(
        self,
        new_snap: ContextSnapshot,
        *,
        refresh_interval: int = 4,
        refresh_bytes: int = 16384,
    ) -> tuple[str, ContextSnapshot]:
        """Compute minimal append-only `<context_update>` using 4 dynamic sync strategies + periodic refresh."""
        updates: list[str] = []
        next_diff_count = self.diff_count_since_refresh
        next_bytes = self.bytes_since_refresh
        force_full_refresh = (
            self.diff_count_since_refresh >= refresh_interval or self.bytes_since_refresh >= refresh_bytes
        )

        # Strategy 3: Field-level diff for user_context
        uc_changes: list[str] = []
        for k in ("timezone", "memory_mode", "persona", "profile_context"):
            old_v = self.user_context.get(k, "")
            new_v = new_snap.user_context.get(k, "")
            if old_v != new_v:
                if not new_v and old_v:
                    uc_changes.append(f'<{k} cleared="true"/>')
                else:
                    uc_changes.append(f"<{k}>{new_v}</{k}>")
        if uc_changes:
            updates.append("<user_context_update>\n" + "\n".join(uc_changes) + "\n</user_context_update>")

        # Text blocks with explicit cleared="true" when emptied
        for tag, old_v, new_v in (
            ("pinned_memories", self.pinned_memories, new_snap.pinned_memories),
            ("memory_index", self.memory_index, new_snap.memory_index),
            ("history_summary", self.history_summary, new_snap.history_summary),
            ("cross_chat_context", self.cross_chat_context, new_snap.cross_chat_context),
            ("instructions", self.instructions, new_snap.instructions),
        ):
            if old_v != new_v:
                if not new_v and old_v:
                    updates.append(f'<{tag} cleared="true"/>')
                elif new_v:
                    updates.append(f"<{tag}>\n{new_v}\n</{tag}>")

        # Strategy 1 & 4: Row-level diff + empty tag notification + periodic full refresh for long lists
        did_list_diff = False
        did_full_list_refresh = False
        for tag, old_map, new_map in (
            ("attachments", self.attachments, new_snap.attachments),
            ("skills", self.skills, new_snap.skills),
        ):
            if old_map == new_map and not (force_full_refresh and new_map):
                continue
            if not new_map and old_map:
                updates.append(f'<{tag} cleared="true"/>')
                continue
            if force_full_refresh and new_map:
                updates.append(f"<{tag}>\n" + "\n".join(new_map.values()) + f"\n</{tag}>")
                did_full_list_refresh = True
                continue

            added = [new_map[k] for k in new_map if k not in old_map or old_map[k] != new_map[k]]
            removed = [f"- `{k}`" for k in old_map if k not in new_map]
            diff_parts: list[str] = []
            if added:
                diff_parts.append("<added>\n" + "\n".join(added) + "\n</added>")
            if removed:
                diff_parts.append("<removed>\n" + "\n".join(removed) + "\n</removed>")
            diff_block = f"<{tag}_diff>\n" + "\n".join(diff_parts) + f"\n</{tag}_diff>"
            full_block = f"<{tag}>\n" + "\n".join(new_map.values()) + f"\n</{tag}>"

            if len(diff_block) >= len(full_block):
                updates.append(full_block)
                did_full_list_refresh = True
            else:
                updates.append(diff_block)
                did_list_diff = True

        # Strategy 2: Short fields resend directly on change
        if self.rag_scope_mode != new_snap.rag_scope_mode:
            if new_snap.rag_scope_mode == "files_only":
                updates.append('<rag_scope mode="files_only">仅基于已上传文档作答并附带 [[cite:Sn]]。</rag_scope>')
            else:
                updates.append(f'<rag_scope mode="{new_snap.rag_scope_mode}"/>')

        if self.allow_hitl != new_snap.allow_hitl:
            updates.append(f'<allow_hitl value="{str(new_snap.allow_hitl).lower()}"/>')

        if self.external_mcp_summary != new_snap.external_mcp_summary:
            if not new_snap.external_mcp_summary:
                updates.append('<external_mcp cleared="true"/>')
            else:
                updates.append("<external_mcp>\n" + "\n".join(new_snap.external_mcp_summary) + "\n</external_mcp>")

        rendered = "<context_update>\n" + "\n".join(updates) + "\n</context_update>" if updates else ""

        if did_full_list_refresh:
            next_diff_count = 0
            next_bytes = 0
        elif did_list_diff:
            next_diff_count += 1
            next_bytes += len(rendered.encode("utf-8"))
        elif rendered:
            next_bytes += len(rendered.encode("utf-8"))

        updated_snap = ContextSnapshot(
            user_context=dict(new_snap.user_context),
            history_summary=new_snap.history_summary,
            cross_chat_context=new_snap.cross_chat_context,
            pinned_memories=new_snap.pinned_memories,
            memory_index=new_snap.memory_index,
            attachments=dict(new_snap.attachments),
            skills=dict(new_snap.skills),
            rag_scope_mode=new_snap.rag_scope_mode,
            instructions=new_snap.instructions,
            external_mcp_summary=list(new_snap.external_mcp_summary),
            allow_hitl=new_snap.allow_hitl,
            conversation_id=new_snap.conversation_id,
            conversation_kind=new_snap.conversation_kind,
            diff_count_since_refresh=next_diff_count,
            bytes_since_refresh=next_bytes,
        )
        return rendered, updated_snap


@dataclass
class KvSessionState:
    """Persistent per-conversation KV Prefix Cache state."""

    locked_thinking: bool | None = None
    locked_route: str | None = None
    init_context_block: str = ""
    snapshot: ContextSnapshot | None = None
    last_prefix_hash: str | None = None
    turn_count: int = 0

    def to_json(self) -> str:
        return json.dumps(
            {
                "locked_thinking": self.locked_thinking,
                "locked_route": self.locked_route,
                "init_context_block": self.init_context_block,
                "snapshot": self.snapshot.to_dict() if self.snapshot else None,
                "last_prefix_hash": self.last_prefix_hash,
                "turn_count": self.turn_count,
            },
            ensure_ascii=False,
        )

    @classmethod
    def from_json(cls, raw: str | bytes | None) -> KvSessionState:
        if not raw:
            return cls()
        try:
            data = json.loads(raw.decode("utf-8") if isinstance(raw, (bytes, bytearray)) else raw)
            if not isinstance(data, dict):
                return cls()
            return cls(
                locked_thinking=data.get("locked_thinking") if isinstance(data.get("locked_thinking"), bool) else None,
                locked_route=str(data.get("locked_route")) if data.get("locked_route") else None,
                init_context_block=str(data.get("init_context_block") or ""),
                snapshot=ContextSnapshot.from_dict(data.get("snapshot")),
                last_prefix_hash=str(data.get("last_prefix_hash")) if data.get("last_prefix_hash") else None,
                turn_count=int(data.get("turn_count") or 0),
            )
        except Exception:
            return cls()


class KvSessionStore:
    """Stores per-conversation KV session state in Redis with an in-memory fallback for tests."""

    def __init__(self, redis: Any = None, *, ttl_seconds: int = _KV_SESSION_TTL_SECONDS) -> None:
        self._redis = redis
        self._ttl_seconds = ttl_seconds
        self._mem: dict[str, str] = {}

    @staticmethod
    def _key(session_id: str) -> str:
        return f"{_KV_SESSION_KEY_PREFIX}{session_id}"

    async def load(self, session_id: str) -> KvSessionState:
        if not session_id:
            return KvSessionState()
        key = self._key(session_id)
        if self._redis is not None:
            try:
                raw = await self._redis.get(key)
                if raw:
                    return KvSessionState.from_json(raw)
            except Exception as exc:
                logger.debug("KV session load failed for %s: %s", session_id, exc)
        return KvSessionState.from_json(self._mem.get(key))

    async def save(self, session_id: str, state: KvSessionState) -> None:
        if not session_id:
            return
        key = self._key(session_id)
        raw = state.to_json()
        self._mem[key] = raw
        if self._redis is not None:
            try:
                await self._redis.set(key, raw, ex=self._ttl_seconds)
            except Exception as exc:
                logger.debug("KV session save failed for %s: %s", session_id, exc)


def build_append_only_compaction_instruction(keep_recent_turns: int = 3) -> str:
    """Build a cache-friendly tail instruction for append-only session compaction."""
    return (
        "<compaction_instruction>\n"
        f"当前上下文即将达到容量上限，请将「倒数第 {keep_recent_turns} 轮之前」的早期对话压缩为结构化工作态摘要：\n"
        "1. 仅提炼未完成目标、已拍板决策、待决问题与关键实体参数；\n"
        "2. 严禁复述 `<context>` / `<context_update>` 中已有的文件清单或记忆目录；\n"
        "3. 本次为纯摘要压缩指令，严禁调用任何工具，直接输出精炼 Markdown 摘要。\n"
        "</compaction_instruction>"
    )


def hash_message_prefix(messages: list[BaseMessage], *, prefix_len: int | None = None) -> str:
    """Compute a deterministic SHA-256 digest of serialized messages for prefix stability tracking."""
    target = messages[:prefix_len] if prefix_len is not None else messages
    serialized = json.dumps(
        [
            {
                "type": type(m).__name__,
                "content": m.content,
                "tool_calls": getattr(m, "tool_calls", None),
                "tool_call_id": getattr(m, "tool_call_id", None),
                "name": getattr(m, "name", None),
            }
            for m in target
        ],
        ensure_ascii=False,
        sort_keys=True,
        default=str,
    )
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()[:24]


def compute_longest_common_prefix_ratio(prev_messages: list[BaseMessage], curr_messages: list[BaseMessage]) -> float:
    """Return the character-level longest common prefix ratio between two serialized message sequences."""
    def _serialize(msgs: list[BaseMessage]) -> str:
        return json.dumps(
            [
                {
                    "type": type(m).__name__,
                    "content": m.content,
                    "tool_calls": getattr(m, "tool_calls", None),
                    "tool_call_id": getattr(m, "tool_call_id", None),
                }
                for m in msgs
            ],
            ensure_ascii=False,
            sort_keys=True,
            default=str,
        )

    a = _serialize(prev_messages)
    b = _serialize(curr_messages)
    if not a or not b:
        return 0.0
    limit = min(len(a), len(b))
    matched = 0
    while matched < limit and a[matched] == b[matched]:
        matched += 1
    return matched / len(b)
