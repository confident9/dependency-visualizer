"""Модуль извлечения прямых зависимостей для пакетов Rust (Cargo)."""

import json
import os
import urllib.error
import urllib.request
from typing import Callable, Dict, List, Optional, Tuple

DEFAULT_TIMEOUT = 10
HTTP_OK = 200
HTTP_NOT_FOUND = 404
USER_AGENT = "DependencyVisualizer/1.0 (student@mirea.ru)"
CRATES_IO_DEFAULT = "https://crates.io/api/v1/crates"
KIND_NORMAL = "normal"
EMPTY_LENGTH = 0
ZERO_VAL = 0
ONE_STEP = 1
SEMVER_PARTS = 3


class CollectorError(Exception):
    """Исключение при ошибках получения данных о зависимостях."""


class DependencyInfo:
    """Информация об отдельной зависимости пакета."""

    def __init__(
        self,
        name: str,
        req: str = "*",
        optional: bool = False,
        kind: str = KIND_NORMAL,
    ) -> None:
        """Инициализирует описание зависимости.

        Args:
            name: Имя зависимого пакета.
            req: Версионное требование (например, ^1.0).
            optional: Является ли зависимость опциональной.
            kind: Тип зависимости (normal, dev, build).
        """
        self.name = name
        self.req = req
        self.optional = optional
        self.kind = kind

    def __eq__(self, other: object) -> bool:
        """Сравнивает две зависимости на равенство."""
        if not isinstance(other, DependencyInfo):
            return False
        return (
            self.name == other.name
            and self.req == other.req
            and self.optional == other.optional
            and self.kind == other.kind
        )

    def __repr__(self) -> str:
        """Возвращает строковое представление зависимости."""
        return f"DependencyInfo(name='{self.name}', req='{self.req}')"


def _read_local_test_repo(path: str) -> Dict[str, List[str]]:
    """Считывает граф зависимостей из локального тестового файла.

    Args:
        path: Путь к файлу тестового репозитория.

    Returns:
        Словарь смежности {пакет: [зависимости]}.

    Raises:
        CollectorError: Если файл поврежден или не найден.
    """
    if not os.path.exists(path):
        raise CollectorError(
            f"Файл тестового репозитория не найден: {path}"
        )
    try:
        with open(path, "r", encoding="utf-8") as file:
            data = json.load(file)
            if not isinstance(data, dict):
                raise CollectorError(
                    "Тестовый репозиторий должен содержать JSON-объект."
                )
            result: Dict[str, List[str]] = {}
            for k, val in data.items():
                if isinstance(val, list):
                    result[str(k)] = [str(x) for x in val]
                else:
                    result[str(k)] = []
            return result
    except (json.JSONDecodeError, OSError) as err:
        raise CollectorError(
            f"Не удалось прочитать тестовый репозиторий: {err}"
        )


def _handle_http_error(
    err: urllib.error.HTTPError, pkg: str, ver: str
) -> None:
    """Обрабатывает ошибки протокола HTTP при запросе к Crates.io.

    Args:
        err: Исключение HTTPError.
        pkg: Имя пакета.
        ver: Версия пакета.
    """
    if err.code == HTTP_NOT_FOUND:
        raise CollectorError(
            f"Пакет '{pkg}' версии '{ver}' не найден в репозитории."
        )
    raise CollectorError(
        f"Ошибка HTTP при обращении к Crates.io: {err.code} {err.reason}"
    )


def _fetch_json_url(
    target_url: str,
    package: str,
    version: str,
) -> Dict[str, object]:
    """Выполняет HTTP GET запрос к API Crates.io и возвращает JSON.

    Args:
        target_url: Полный URL эндпоинта.
        package: Имя пакета для диагностики.
        version: Версия пакета для диагностики.

    Returns:
        Распарсенный JSON-словарь.

    Raises:
        CollectorError: При сетевых ошибках или HTTP 404.
    """
    req = urllib.request.Request(
        target_url,
        headers={"User-Agent": USER_AGENT},
    )
    try:
        with urllib.request.urlopen(req, timeout=DEFAULT_TIMEOUT) as response:
            body = response.read().decode("utf-8")
            parsed = json.loads(body)
            if not isinstance(parsed, dict):
                raise CollectorError("Некорректный формат ответа Crates.io.")
            return parsed
    except urllib.error.HTTPError as err:
        _handle_http_error(err, package, version)
        return {}
    except (urllib.error.URLError, json.JSONDecodeError, OSError) as err:
        raise CollectorError(
            f"Не удалось получить данные с {target_url}: {err}"
        )


def _fetch_crates_io_json(
    base_url: str,
    package: str,
    version: str,
) -> Dict[str, object]:
    """Запрашивает зависимости пакета с сервера Crates.io.

    Args:
        base_url: Базовый URL API Crates.io.
        package: Имя пакета.
        version: Версия пакета.

    Returns:
        Словарь с ответом сервера.
    """
    clean_url = base_url.rstrip("/")
    target_url = f"{clean_url}/{package}/{version}/dependencies"
    return _fetch_json_url(target_url, package, version)


def _parse_dependencies_payload(
    payload: Dict[str, object],
    include_optional: bool = False,
) -> List[DependencyInfo]:
    """Извлекает список зависимостей из ответа Crates.io.

    Args:
        payload: Распарсенный ответ API Crates.io.
        include_optional: Включать ли опциональные зависимости.

    Returns:
        Список объектов DependencyInfo.
    """
    raw_deps = payload.get("dependencies", [])
    if not isinstance(raw_deps, list):
        return []
    dependencies: List[DependencyInfo] = []
    for item in raw_deps:
        if not isinstance(item, dict):
            continue
        kind = str(item.get("kind", KIND_NORMAL))
        if kind != KIND_NORMAL:
            continue
        opt = bool(item.get("optional", False))
        if opt and not include_optional:
            continue
        crate_id = str(item.get("crate_id", "")).strip()
        req = str(item.get("req", "*")).strip()
        if len(crate_id) > EMPTY_LENGTH:
            dependencies.append(
                DependencyInfo(
                    name=crate_id,
                    req=req,
                    optional=opt,
                    kind=kind,
                )
            )
    return dependencies


def _get_test_dependencies(
    package_name: str,
    repo_url: str,
) -> List[DependencyInfo]:
    """Извлекает прямые зависимости из файла тестового репозитория.

    Args:
        package_name: Имя пакета.
        repo_url: Путь к файлу репозитория.

    Returns:
        Список объектов DependencyInfo.
    """
    data = _read_local_test_repo(repo_url)
    if package_name not in data:
        raise CollectorError(
            f"Пакет '{package_name}' отсутствует в тестовом репозитории."
        )
    return [DependencyInfo(name=d) for d in sorted(data[package_name])]


def get_direct_dependencies(
    package_name: str,
    repo_url: str,
    test_mode: bool,
    package_version: Optional[str] = None,
) -> List[DependencyInfo]:
    """Получает список прямых зависимостей пакета.

    Args:
        package_name: Имя анализируемого пакета.
        repo_url: URL или локальный путь к репозиторию.
        test_mode: Режим тестового репозитория.
        package_version: Версия пакета (для реального репозитория).

    Returns:
        Список прямых зависимостей.

    Raises:
        CollectorError: При возникновении ошибок сбора данных.
    """
    if test_mode:
        return _get_test_dependencies(package_name, repo_url)

    version = package_version or ""
    if len(version.strip()) == EMPTY_LENGTH:
        raise CollectorError(
            "Не указана версия пакета для реального репозитория."
        )

    if os.path.isfile(repo_url):
        data = _read_local_test_repo(repo_url)
        return [
            DependencyInfo(name=d)
            for d in sorted(data.get(package_name, []))
        ]

    payload = _fetch_crates_io_json(repo_url, package_name, version)
    return _parse_dependencies_payload(payload)


def format_direct_dependencies(
    package_name: str,
    version: str,
    dependencies: List[DependencyInfo],
) -> str:
    """Форматирует список прямых зависимостей для вывода на экран.

    Args:
        package_name: Имя пакета.
        version: Версия пакета.
        dependencies: Список прямых зависимостей.

    Returns:
        Текстовое представление прямых зависимостей.
    """
    title = (
        f"Прямые зависимости пакета '{package_name}' (версия {version}):"
    )
    if not dependencies:
        return f"{title}\n  (зависимостей нет)"
    lines = [title]
    for dep in dependencies:
        lines.append(f"  - {dep.name} ({dep.req})")
    return "\n".join(lines)


def _parse_semver(version_str: str) -> Optional[Tuple[int, int, int]]:
    """Преобразует строку версии вида X.Y.Z в кортеж целых чисел."""
    base = version_str.strip().split("-")[ZERO_VAL].split("+")[ZERO_VAL]
    if len(base) == EMPTY_LENGTH:
        return None
    parts: List[int] = []
    for piece in base.split("."):
        if not piece.isdigit():
            return None
        parts.append(int(piece))
    while len(parts) < SEMVER_PARTS:
        parts.append(ZERO_VAL)
    return (parts[ZERO_VAL], parts[ONE_STEP], parts[ONE_STEP + ONE_STEP])


def _caret_upper_bound(
    req_ver: Tuple[int, int, int],
) -> Tuple[int, int, int]:
    """Вычисляет верхнюю границу SemVer для требования формата Cargo."""
    maj, min_v, pat = req_ver
    if maj > ZERO_VAL:
        return (maj + ONE_STEP, ZERO_VAL, ZERO_VAL)
    if min_v > ZERO_VAL:
        return (ZERO_VAL, min_v + ONE_STEP, ZERO_VAL)
    return (ZERO_VAL, ZERO_VAL, pat + ONE_STEP)


def _is_wildcard_req(req: str) -> bool:
    """Проверяет, является ли требование версии открытым диапазоном."""
    if not req or req == "*":
        return True
    return any(sym in req for sym in (",", ">", "<", "~"))


def _matches_version_req(candidate: str, req: str) -> bool:
    """Проверяет соответствие версии-кандидата требованию Cargo."""
    if not candidate or "-" in candidate:
        return False
    cleaned = req.strip().lstrip("^=")
    if _is_wildcard_req(cleaned):
        return True
    ver = _parse_semver(candidate)
    req_ver = _parse_semver(cleaned)
    if ver is None or req_ver is None:
        return False
    return req_ver <= ver < _caret_upper_bound(req_ver)


def _extract_valid_versions(
    versions: List[object],
) -> List[Tuple[Tuple[int, int, int], str]]:
    """Отбирает активные (не yanked) версии с корректным SemVer."""
    result: List[Tuple[Tuple[int, int, int], str]] = []
    for entry in versions:
        if not isinstance(entry, dict) or entry.get("yanked", False):
            continue
        num = str(entry.get("num", "")).strip()
        parsed = _parse_semver(num)
        if num and parsed is not None:
            result.append((parsed, num))
    return result


def _select_matching_version(
    versions: List[object], req: str
) -> Optional[str]:
    """Выбирает подходящую непомеченную как yanked версию пакета."""
    valid = _extract_valid_versions(versions)
    if not valid:
        return None
    matched = [
        pair for pair in valid if _matches_version_req(pair[ONE_STEP], req)
    ]
    pool = matched if matched else valid
    return max(pool, key=lambda pair: pair[ZERO_VAL])[ONE_STEP]


def _resolve_crate_version(
    base_url: str, package: str, req: str
) -> str:
    """Запрашивает список версий с Crates.io и выбирает подходящую."""
    clean_url = base_url.rstrip("/")
    target_url = f"{clean_url}/{package}/versions"
    payload = _fetch_json_url(target_url, package, req)
    raw_versions = payload.get("versions", [])
    if not isinstance(raw_versions, list):
        raise CollectorError(
            f"Некорректный список версий для '{package}'."
        )
    chosen = _select_matching_version(raw_versions, req)
    if chosen is None:
        raise CollectorError(
            f"Не найдена доступная версия для '{package}' ({req})."
        )
    return chosen


class FetcherState:
    """Состояние поставщика зависимостей для обхода графа Crates.io."""

    def __init__(
        self, repo_url: str, test_mode: bool, root_version: str
    ) -> None:
        """Инициализирует кэш версий и параметров запроса."""
        self.repo_url = repo_url
        self.test_mode = test_mode
        self.root_version = root_version
        self.version_cache: Dict[str, str] = {}
        self.req_cache: Dict[str, str] = {}
        self.is_first = True

    def resolve_target_version(self, pkg_name: str) -> str:
        """Определяет версию для запрашиваемого пакета."""
        if self.test_mode or os.path.isfile(self.repo_url):
            return self.root_version
        if self.is_first:
            self.is_first = False
            self.version_cache[pkg_name] = self.root_version
            return self.root_version
        if pkg_name not in self.version_cache:
            req_val = self.req_cache.get(pkg_name, "*")
            self.version_cache[pkg_name] = _resolve_crate_version(
                self.repo_url, pkg_name, req_val
            )
        return self.version_cache[pkg_name]

    def fetch(self, pkg_name: str) -> List[str]:
        """Возвращает список имен прямых зависимостей пакета."""
        try:
            ver = self.resolve_target_version(pkg_name)
            deps = get_direct_dependencies(
                package_name=pkg_name,
                repo_url=self.repo_url,
                test_mode=self.test_mode,
                package_version=ver,
            )
            for dep in deps:
                self.req_cache.setdefault(dep.name, dep.req)
            return [dep.name for dep in deps]
        except CollectorError:
            return []


def create_dependency_fetcher(
    repo_url: str,
    test_mode: bool,
    root_version: str = "",
) -> Callable[[str], List[str]]:
    """Создает функцию получения зависимостей для алгоритма DFS.

    Args:
        repo_url: URL или путь к репозиторию.
        test_mode: Флаг тестового режима.
        root_version: Версия корневого пакета.

    Returns:
        Функция, принимающая имя пакета и возвращающая имена зависимостей.
    """
    state = FetcherState(repo_url, test_mode, root_version)
    return state.fetch

