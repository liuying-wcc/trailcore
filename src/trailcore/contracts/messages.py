from typing import Literal, Annotated,ClassVar

from enum import StrEnum
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator, AfterValidator, JsonValue, model_validator
import re
import json

from .tools import ToolResultStatus


class Role(StrEnum):
    SYSTEM = "system"
    DEVELOPER = "developer"
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"

class ContractModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        frozen=True
    )

class ContentProvenance(ContractModel):
    origin_kind : Literal[
        "user_input",
        "model_output",
        "tool_output",
        "workspace_file",
        "retrieval",
        "summary",
        "application"
    ]
    source_ref : str | None = None

class PartBase(ContractModel):
    provenance : ContentProvenance | None = None

BLOB_REF_PATTERN = re.compile(
    r"blob:sha256:[0-9a-f]{64}\Z"
)

def validate_resource_uri(value : str) -> str:
    if BLOB_REF_PATTERN.match(value):
        return value
    if any(ch.isspace() or ord(ch) < 32 for ch in value):
        raise ValueError("Invalid resource URI")
    parsed = urlsplit(value)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username is not None or parsed.password is not None:
        raise ValueError("Unsupported resource URI")
    return value

ResourceUri = Annotated[
    str,
    AfterValidator(validate_resource_uri)
]

MIME_PATTERN = re.compile(
    r"[a-z0-9!#$&^_.+-]+/[a-z0-9!#$&^_.+-]+\Z"
)

class ResourcePart(PartBase):
    uri : ResourceUri
    mime_type : str = Field(min_length=1)
    media_prefix : ClassVar[str | None] = None

    @field_validator("mime_type",mode="after")
    @classmethod
    def validate_mime_type(cls,value : str) -> str:
        normalized = value.strip().lower()
        if not MIME_PATTERN.match(normalized):
            raise ValueError("Invalid mime type")

        if cls.media_prefix is not None and not normalized.startswith(cls.media_prefix):
            raise ValueError(f"Expected MIME prefix:{cls.media_prefix}")

        return normalized

class ImagePart(ResourcePart):
    type : Literal["image"]
    media_prefix : ClassVar[str] = "image/"
    width : int | None = Field(default=None,gt=0)
    height : int | None = Field(default=None,gt=0)

class AudioPart(ResourcePart):
    type : Literal["audio"]
    media_prefix : ClassVar[str] = "audio/"
    duration_ms : int | None = Field(default=None,gt=0)
    width: int | None = Field(default=None, gt=0)
    height: int | None = Field(default=None, gt=0)

class FilePart(ResourcePart):
    type : Literal["file"]
    filename : str | None = Field(default=None,min_length=1)
    size_bytes : int | None = Field(default=None,ge=0)

def validate_json_object(value : dict[str,JsonValue]) -> dict[str,JsonValue]:
    try:
        json.dumps(value,allow_nan=False)
    except (TypeError,ValueError,OverflowError) as exc:
        raise ValueError("Tool data must be a valid JSON object") from exc
    return value

class ToolPartBase(PartBase):
    call_id : str = Field(min_length=1)
    name : str = Field(min_length=1)

    @field_validator("call_id","name")
    @classmethod
    def validate_identifier(cls,value : str) -> str:
        if not value.strip():
            raise ValueError("Tool Call ID and name cannot be empty")
        return value

class ToolCallPart(ToolPartBase):
    type : Literal["tool_call"] = "tool_call"
    arguments : dict[str,JsonValue]
    provider_call_ref : str | None = None
    raw_arguments : ResourceUri | None = None

    @field_validator("arguments",mode="after")
    @classmethod
    def validate_arguments(cls,value : dict[str,JsonValue]) -> dict[str,JsonValue]:
        return validate_json_object(value)

class ToolResultPart(ToolPartBase):
    type : Literal["tool_result"] = "tool_result"
    status : ToolResultStatus
    output : str = ""
    output_reef : ResourceUri | None = None
    data : dict[str,JsonValue] | None = None
    error_code : str | None = None
    execution_id : str | None = None
    artifact_refs : list[ResourceUri] = Field(default_factory=list)

class CitationAnnotation(ContractModel):
    start : int = Field(ge=0)
    end : int = Field(gt=0)
    source_ref : str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_range(self):
        if self.start > self.end:
            raise ValueError("Citation start must be smaller than end")
        if not self.source_ref.strip():
            raise ValueError("source_ref cannot be blank")
        return self

class TextPart(PartBase):
    type : Literal["text"] = "text"
    text : str
    annotations : list[CitationAnnotation] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_annotations(self):
        text_length = len(self.text)
        for annotation in self.annotations:
            if annotation.end > text_length:
                raise ValueError("Citation range exceeds text length")
        return self
class StructureDataPart(PartBase):
    type : Literal["structure_data"] = "structure_data"
    data : dict[str,JsonValue]

    @field_validator("data",mode="after")
    @classmethod
    def validate_data(cls,value : dict[str,JsonValue]) -> dict[str,JsonValue]:
        return validate_json_object(value)

class ReasoningRefParrt(PartBase):
    type  : Literal["reasoning_ref"] = "reasoning_ref"
    state_ref : str = Field(min_length=1)
    provider_id : str = Field(min_length=1)
    profile_id : str = Field(min_length=1)

    @field_validator(
        "state_ref",
        "provider_id",
        "profile_id",
        mode="after"
    )
    @classmethod
    def validate_idtentifier(cls,value : str) -> str:
        if not value.strip():
            raise ValueError("Reference identifier cannot be blank")
        return value

class RefusalPart(PartBase):
    type : Literal["refusal"] = "refusal"
    reason : str = Field(min_length=1)
    code : str | None = Field(default=None,min_length=1)

    @field_validator(
        "reason",
        "code",
        mode="after"
    )
    @classmethod
    def validate_nonblank(cls,value : str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("Refusal field cannot be blank")
        return value

