"""资产批量操作请求体：批量归档、发布、改标签、改归属族。"""

from pydantic import BaseModel, Field


class BulkArchiveRequest(BaseModel):
    atom_ids: list[str] = Field(min_length=1, max_length=200)


class BulkPublishRequest(BaseModel):
    atom_ids: list[str] = Field(min_length=1, max_length=200)


class BulkTagsRequest(BaseModel):
    atom_ids: list[str] = Field(min_length=1, max_length=200)
    add: list[str] = Field(default_factory=list, max_length=50)
    remove: list[str] = Field(default_factory=list, max_length=50)


class BulkFamilyRequest(BaseModel):
    atom_ids: list[str] = Field(min_length=1, max_length=200)
    family_id: str | None = None
