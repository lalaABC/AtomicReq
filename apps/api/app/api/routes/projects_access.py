from app.api.deps import SessionDep
from app.core.actor import ActorDep
from app.services import project_service


def project_access(project_id: str, session: SessionDep, actor: ActorDep) -> None:
    """Every project-scoped route resolves through the approved data scope first."""
    project_service.require_project_access(session, project_id, actor)
