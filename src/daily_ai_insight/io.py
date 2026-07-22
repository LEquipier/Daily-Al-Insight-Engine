"""Deterministic artifact I/O, hashing, and JSON Schema validation."""

import hashlib
import json
from pathlib import Path
from typing import Any, Iterable, List, Type, TypeVar

from jsonschema import Draft202012Validator
from pydantic import BaseModel

from .config import REPO_ROOT
from .models import SCHEMA_MODELS


ModelT = TypeVar("ModelT", bound=BaseModel)


def jsonable(value: Any) -> Any:
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json")
    return value


def write_jsonl(path: Path, records: Iterable[Any]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(jsonable(record), ensure_ascii=False, sort_keys=True) + "\n")
            count += 1
    return count


def read_jsonl(path: Path, model: Type[ModelT]) -> List[ModelT]:
    records: List[ModelT] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                records.append(model.model_validate_json(line))
            except Exception as exc:
                raise ValueError(f"Invalid record at {path}:{line_number}: {exc}") from exc
    return records


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(jsonable(value), ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def read_json(path: Path, model: Type[ModelT]) -> ModelT:
    return model.model_validate_json(path.read_text(encoding="utf-8"))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(65536), b""):
            digest.update(block)
    return digest.hexdigest()


def export_schemas(schema_dir: Path = REPO_ROOT / "schemas") -> List[Path]:
    schema_dir.mkdir(parents=True, exist_ok=True)
    paths: List[Path] = []
    for name, model in SCHEMA_MODELS.items():
        path = schema_dir / f"{name}.schema.json"
        path.write_text(json.dumps(model.model_json_schema(), ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        paths.append(path)
    return paths


def validate_against_schema(name: str, value: Any, schema_dir: Path = REPO_ROOT / "schemas") -> None:
    schema_path = schema_dir / f"{name}.schema.json"
    if not schema_path.exists():
        export_schemas(schema_dir)
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    Draft202012Validator(schema, format_checker=Draft202012Validator.FORMAT_CHECKER).validate(jsonable(value))
