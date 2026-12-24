from fastapi import APIRouter, Depends

from app.api.routes import (
    agent,
    ai_config,
    artifacts,
    asset_copilot,
    asset_hierarchy,
    atoms,
    audit,
    auth,
    baselines,
    candidates,
    capabilities,
    closure_review,
    compositions,
    doc_templates,
    documents,
    families,
    health,
    modules,
    processes,
    project_memory,
    project_questions,
    project_review_docs,
    projects,
    prototype_runs,
    prototypes,
    rbac,
    rules,
    testcases,
)
from app.core.actor import get_actor

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)

protected_router = APIRouter(dependencies=[Depends(get_actor)])
protected_router.include_router(artifacts.router)
protected_router.include_router(atoms.router)
protected_router.include_router(asset_hierarchy.router)
protected_router.include_router(asset_copilot.router)
protected_router.include_router(capabilities.router)
protected_router.include_router(agent.router)
protected_router.include_router(modules.router)
protected_router.include_router(rules.router)
protected_router.include_router(processes.router)
protected_router.include_router(families.router)
protected_router.include_router(compositions.router)
protected_router.include_router(candidates.router)
protected_router.include_router(projects.router)
protected_router.include_router(project_memory.router)
protected_router.include_router(project_questions.router)
protected_router.include_router(project_review_docs.router)
protected_router.include_router(closure_review.router)
protected_router.include_router(prototypes.router)
protected_router.include_router(prototype_runs.router)
protected_router.include_router(rbac.router)
protected_router.include_router(ai_config.router)
protected_router.include_router(baselines.router)
protected_router.include_router(testcases.router)
protected_router.include_router(doc_templates.router)
protected_router.include_router(documents.router)
protected_router.include_router(audit.router)
api_router.include_router(protected_router)
