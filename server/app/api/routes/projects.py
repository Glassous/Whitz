import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.api.schemas import (
    ProjectCreate,
    ProjectDetailOut,
    ProjectFileAttachRequest,
    ProjectFileOut,
    ProjectOut,
    ProjectUpdate,
)
from app.db.models import Conversation, ConversationFile, Project, ProjectFile, User
from app.db.session import get_db
from app.services import audit

router = APIRouter(prefix="/api/projects", tags=["projects"])


async def _get_owned_project(
    db: AsyncSession, user_id: uuid.UUID, project_id: uuid.UUID
) -> Project:
    proj = await db.get(Project, project_id)
    if proj is None or proj.user_id != user_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "项目空间不存在")
    return proj


async def _project_counts(
    db: AsyncSession, user_id: uuid.UUID, project_ids: list[uuid.UUID]
) -> tuple[dict[uuid.UUID, int], dict[uuid.UUID, int]]:
    if not project_ids:
        return {}, {}
    conv_rows = (
        await db.execute(
            select(Conversation.project_id, func.count(Conversation.id))
            .where(
                Conversation.user_id == user_id,
                Conversation.project_id.in_(project_ids),
            )
            .group_by(Conversation.project_id)
        )
    ).all()
    file_rows = (
        await db.execute(
            select(ProjectFile.project_id, func.count(ProjectFile.id))
            .where(
                ProjectFile.user_id == user_id,
                ProjectFile.project_id.in_(project_ids),
            )
            .group_by(ProjectFile.project_id)
        )
    ).all()
    return (
        {pid: int(cnt) for pid, cnt in conv_rows if pid is not None},
        {pid: int(cnt) for pid, cnt in file_rows if pid is not None},
    )


def _to_project_out(
    proj: Project,
    conv_counts: dict[uuid.UUID, int] | None = None,
    file_counts: dict[uuid.UUID, int] | None = None,
) -> ProjectOut:
    return ProjectOut(
        id=proj.id,
        name=proj.name,
        description=proj.description or "",
        icon=proj.icon or "",
        color=proj.color or "",
        system_prompt=proj.system_prompt or "",
        default_model_id=proj.default_model_id,
        default_model_route=proj.default_model_route or "auto",
        default_skills=list(proj.default_skills or []),
        memory_mode=proj.memory_mode or "inherit",
        is_archived=bool(proj.is_archived),
        sort_order=int(proj.sort_order or 0),
        conversation_count=(conv_counts or {}).get(proj.id, 0),
        file_count=(file_counts or {}).get(proj.id, 0),
        created_at=proj.created_at,
        updated_at=proj.updated_at,
    )


@router.get("", response_model=list[ProjectOut])
async def list_projects(
    include_archived: bool = Query(default=False),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ProjectOut]:
    stmt = select(Project).where(Project.user_id == user.id)
    if not include_archived:
        stmt = stmt.where(Project.is_archived.is_(False))
    stmt = stmt.order_by(Project.sort_order.asc(), Project.updated_at.desc(), Project.created_at.desc())
    projects = list((await db.execute(stmt)).scalars().all())
    conv_counts, file_counts = await _project_counts(db, user.id, [p.id for p in projects])
    return [_to_project_out(p, conv_counts, file_counts) for p in projects]


@router.post("", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
async def create_project(
    body: ProjectCreate,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ProjectOut:
    proj = Project(
        user_id=user.id,
        name=body.name.strip(),
        description=(body.description or "").strip(),
        icon=(body.icon or "").strip(),
        color=(body.color or "").strip(),
        system_prompt=(body.system_prompt or "").strip(),
        default_model_id=body.default_model_id,
        default_model_route=body.default_model_route,
        default_skills=[s.strip() for s in body.default_skills if (s or "").strip()],
        memory_mode=body.memory_mode,
    )
    db.add(proj)
    await db.commit()
    await db.refresh(proj)
    await audit.record(
        "project.create",
        actor=user,
        target_type="project",
        target_id=proj.id,
        request=request,
        metadata={"name": proj.name},
    )
    return _to_project_out(proj)


@router.get("/{project_id}", response_model=ProjectDetailOut)
async def get_project(
    project_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ProjectDetailOut:
    proj = await _get_owned_project(db, user.id, project_id)
    conv_counts, file_counts = await _project_counts(db, user.id, [proj.id])
    rows = (
        await db.execute(
            select(ConversationFile)
            .join(ProjectFile, ProjectFile.file_id == ConversationFile.id)
            .where(
                ProjectFile.project_id == proj.id,
                ProjectFile.user_id == user.id,
                ConversationFile.user_id == user.id,
            )
            .order_by(ProjectFile.created_at.desc())
        )
    ).scalars().all()
    files_out = [
        ProjectFileOut(
            id=f.id,
            filename=f.filename,
            ext=f.ext,
            mime_type=f.mime_type,
            category=f.category,
            size_bytes=f.size_bytes,
            index_status=f.index_status or "ready",
            created_at=f.created_at,
        )
        for f in rows
    ]
    base = _to_project_out(proj, conv_counts, file_counts)
    return ProjectDetailOut(**base.model_dump(), files=files_out)


@router.patch("/{project_id}", response_model=ProjectOut)
async def update_project(
    project_id: uuid.UUID,
    body: ProjectUpdate,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ProjectOut:
    proj = await _get_owned_project(db, user.id, project_id)
    fields = body.model_fields_set
    if "name" in fields and body.name is not None:
        proj.name = body.name.strip()
    if "description" in fields and body.description is not None:
        proj.description = body.description.strip()
    if "icon" in fields and body.icon is not None:
        proj.icon = body.icon.strip()
    if "color" in fields and body.color is not None:
        proj.color = body.color.strip()
    if "system_prompt" in fields and body.system_prompt is not None:
        proj.system_prompt = body.system_prompt.strip()
    if "default_model_id" in fields:
        proj.default_model_id = body.default_model_id
    if "default_model_route" in fields and body.default_model_route is not None:
        proj.default_model_route = body.default_model_route
    if "default_skills" in fields and body.default_skills is not None:
        proj.default_skills = [s.strip() for s in body.default_skills if (s or "").strip()]
    if "memory_mode" in fields and body.memory_mode is not None:
        proj.memory_mode = body.memory_mode
    if "is_archived" in fields and body.is_archived is not None:
        proj.is_archived = bool(body.is_archived)
    if "sort_order" in fields and body.sort_order is not None:
        proj.sort_order = int(body.sort_order)

    await db.commit()
    await db.refresh(proj)
    await audit.record(
        "project.update",
        actor=user,
        target_type="project",
        target_id=proj.id,
        request=request,
        metadata={"fields": sorted(fields)},
    )
    conv_counts, file_counts = await _project_counts(db, user.id, [proj.id])
    return _to_project_out(proj, conv_counts, file_counts)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(
    project_id: uuid.UUID,
    request: Request,
    delete_conversations: bool = Query(default=False),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    proj = await _get_owned_project(db, user.id, project_id)
    if delete_conversations:
        await db.execute(
            delete(Conversation).where(
                Conversation.user_id == user.id,
                Conversation.project_id == proj.id,
                Conversation.kind != "main",
            )
        )
    else:
        await db.execute(
            update(Conversation)
            .where(Conversation.user_id == user.id, Conversation.project_id == proj.id)
            .values(project_id=None)
        )
    await db.delete(proj)
    await db.commit()
    await audit.record(
        "project.delete",
        actor=user,
        target_type="project",
        target_id=project_id,
        request=request,
        metadata={"delete_conversations": delete_conversations},
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{project_id}/files", response_model=ProjectDetailOut)
async def attach_project_files(
    project_id: uuid.UUID,
    body: ProjectFileAttachRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ProjectDetailOut:
    proj = await _get_owned_project(db, user.id, project_id)
    files = list(
        (
            await db.execute(
                select(ConversationFile).where(
                    ConversationFile.id.in_(body.file_ids),
                    ConversationFile.user_id == user.id,
                )
            )
        )
        .scalars()
        .all()
    )
    existing_ids = set(
        (
            await db.execute(
                select(ProjectFile.file_id).where(ProjectFile.project_id == proj.id)
            )
        )
        .scalars()
        .all()
    )
    for f in files:
        if f.id not in existing_ids:
            db.add(ProjectFile(project_id=proj.id, file_id=f.id, user_id=user.id))
    await db.commit()
    return await get_project(project_id=project_id, user=user, db=db)


@router.delete("/{project_id}/files/{file_id}", status_code=status.HTTP_204_NO_CONTENT)
async def detach_project_file(
    project_id: uuid.UUID,
    file_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    await _get_owned_project(db, user.id, project_id)
    await db.execute(
        delete(ProjectFile).where(
            ProjectFile.project_id == project_id,
            ProjectFile.file_id == file_id,
            ProjectFile.user_id == user.id,
        )
    )
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
