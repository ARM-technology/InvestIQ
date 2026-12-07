from pathlib import Path

ENV_PATH = Path(__file__).resolve().parent / ".env"
DEFAULT_MODEL = "gemini-2.5-flash"


def _read_env_lines(env_path: Path = ENV_PATH) -> dict[str, str]:
    """قراءة محتوى ملف .env إلى قاموس."""
    if not env_path.exists():
        return {}

    data: dict[str, str] = {}
    for line in env_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        data[key.strip()] = value.strip().strip('"').strip("'")
    return data


def _write_env_lines(data: dict[str, str], env_path: Path = ENV_PATH) -> None:
    """كتابة القاموس إلى ملف .env."""
    env_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"{key}={value}" for key, value in data.items()]
    env_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


# 1. دالة الإضافة (تنشئ .env وتخزن api_key + model)
def save_env(
    api_key: str,
    model: str = DEFAULT_MODEL,
    env_path: Path = ENV_PATH,
) -> Path:
    if not isinstance(api_key, str) or not api_key.strip():
        raise ValueError("الباراميتر 'api_key' إجباري ولا يمكن أن يكون فارغاً.")
    if not isinstance(model, str) or not model.strip():
        raise ValueError("الباراميتر 'model' إجباري ولا يمكن أن يكون فارغاً.")

    data = _read_env_lines(env_path)
    data["GEMINI_API_KEY"] = api_key.strip()
    data["GEMINI_MODEL"] = model.strip()
    _write_env_lines(data, env_path)
    return env_path


# 2. دالة الجلب (تجلب اللي في المستند)
def get_env(env_path: Path = ENV_PATH) -> dict[str, str | None]:
    if not env_path.exists():
        _write_env_lines({"GEMINI_API_KEY": "", "GEMINI_MODEL": DEFAULT_MODEL}, env_path)

    data = _read_env_lines(env_path)
    return {
        "api_key": data.get("GEMINI_API_KEY") or None,
        "model": data.get("GEMINI_MODEL") or None,
    }


# 3. دالة تعديل الموديل
def update_model(model: str, env_path: Path = ENV_PATH) -> dict[str, str | None]:
    if not isinstance(model, str) or not model.strip():
        raise ValueError("الباراميتر 'model' إجباري ولا يمكن أن يكون فارغاً.")

    data = _read_env_lines(env_path)
    if "GEMINI_API_KEY" not in data:
        data["GEMINI_API_KEY"] = ""
    data["GEMINI_MODEL"] = model.strip()
    _write_env_lines(data, env_path)
    return get_env(env_path)


# 4. دالة تعديل الـ api_key
def update_api_key(api_key: str, env_path: Path = ENV_PATH) -> dict[str, str | None]:
    if not isinstance(api_key, str) or not api_key.strip():
        raise ValueError("الباراميتر 'api_key' إجباري ولا يمكن أن يكون فارغاً.")

    data = _read_env_lines(env_path)
    if "GEMINI_MODEL" not in data:
        data["GEMINI_MODEL"] = DEFAULT_MODEL
    data["GEMINI_API_KEY"] = api_key.strip()
    _write_env_lines(data, env_path)
    return get_env(env_path)