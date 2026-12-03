import json
import os
import threading
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Protocol

from pydantic import ValidationError

from app.models import LibraryConfig, RawConfig, ShellConfig


class ConfigError(Exception):
    def __init__(self, errors: List[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


@dataclass
class ReloadReport:
    added: List[str] = field(default_factory=list)
    removed: List[str] = field(default_factory=list)
    changed: List[str] = field(default_factory=list)
    rebaseline: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


class LibrarySource(Protocol):
    def fetch(self) -> RawConfig: ...


class StaticFileSource:
    def __init__(self, path: str):
        self.path = path

    def fetch(self) -> RawConfig:
        if not os.path.exists(self.path):
            raise ConfigError([f"config file not found: {self.path}"])
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                payload = json.load(f)
        except json.JSONDecodeError as exc:
            raise ConfigError([f"{self.path} is not valid JSON: {exc}"]) from exc
        return _validate(payload, self.path)


def _validate(payload, origin: str) -> RawConfig:
    try:
        return RawConfig.model_validate(payload)
    except ValidationError as exc:
        errors = [
            f"{origin}: {'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()
        ]
        raise ConfigError(errors) from exc


class LibraryRegistry:
    def __init__(self, source: LibrarySource):
        self._source = source
        self._lock = threading.RLock()
        self._raw: Optional[RawConfig] = None
        self._libraries: Dict[str, LibraryConfig] = {}
        self._shell: Optional[ShellConfig] = None

    def load(self) -> None:
        raw = self._source.fetch()
        with self._lock:
            self._apply(raw)

    def _apply(self, raw: RawConfig) -> None:
        self._raw = raw
        self._shell = ShellConfig(raw)
        self._libraries = {e.id: LibraryConfig(e, raw) for e in raw.libraries}

    def reload(self) -> ReloadReport:
        try:
            raw = self._source.fetch()
        except ConfigError as exc:
            return ReloadReport(errors=exc.errors)

        with self._lock:
            before = dict(self._libraries)
            self._apply(raw)
            after = self._libraries

            report = ReloadReport(
                added=sorted(set(after) - set(before)),
                removed=sorted(set(before) - set(after)),
            )
            for lib_id in sorted(set(before) & set(after)):
                old, new = before[lib_id], after[lib_id]
                if old.config_hash != new.config_hash:
                    report.changed.append(lib_id)
                    report.rebaseline.append(lib_id)
                elif (old.weight, old.tier, old.enabled, old.label) != (
                    new.weight,
                    new.tier,
                    new.enabled,
                    new.label,
                ):
                    report.changed.append(lib_id)
            return report

    @property
    def raw(self) -> RawConfig:
        with self._lock:
            if self._raw is None:
                raise ConfigError(["registry not loaded"])
            return self._raw

    @property
    def shell(self) -> ShellConfig:
        with self._lock:
            if self._shell is None:
                raise ConfigError(["registry not loaded"])
            return self._shell

    def libraries(self, include_disabled: bool = False) -> List[LibraryConfig]:
        with self._lock:
            values = list(self._libraries.values())
        return values if include_disabled else [lib for lib in values if lib.enabled]

    def ids(self, include_disabled: bool = False) -> List[str]:
        return [lib.id for lib in self.libraries(include_disabled)]

    def get(self, lib_id: str) -> Optional[LibraryConfig]:
        with self._lock:
            return self._libraries.get(lib_id)

    def require(self, lib_id: str) -> LibraryConfig:
        lib = self.get(lib_id)
        if lib is None:
            raise KeyError(lib_id)
        return lib
