import json
import threading
from datetime import datetime, timedelta
from typing import Any
import requests

from saveapienv import get_env, save_env, update_api_key, update_model
from savedata import (
    add_message,
    add_task,
    delete_task,
    get_all_tasks,
    init_db,
    update_task,
)

# Supports sends_2.py or sends.py depending on project file name
try:
    from sends_2 import send_post
except ImportError:
    from sends import send_post


# ==========================================
# 1. X Session Credentials in RAM Only
# ==========================================
RAM_X_SESSION: dict[str, str | None] = {
    "user_id": None,
    "token": None,
    "ct0": None,
    "transaction_id": None,
}

# Active background agents in RAM: {task_id: {"stop_event": Event, "thread": Thread}}
ACTIVE_AGENTS: dict[int, dict[str, Any]] = {}
AGENTS_LOCK = threading.Lock()


def _ask_gemini(prompt: str, system_instruction: str | None = None) -> str:
    """Call Gemini API using key and model stored in .env."""
    env_cfg = get_env()
    api_key = env_cfg.get("api_key")
    model = env_cfg.get("model") or "gemini-2.5-flash"

    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not set. Go to ENV menu and add your API key.")

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    payload: dict[str, Any] = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}]
    }
    if system_instruction:
        payload["system_instruction"] = {"parts": [{"text": system_instruction}]}

    resp = requests.post(
        url,
        params={"key": api_key},
        json=payload,
        timeout=30,
    )
    resp.raise_for_status()
    data = resp.json()

    candidates = data.get("candidates") or []
    if not candidates:
        raise RuntimeError(f"Unexpected Gemini response: {data}")

    parts = candidates[0].get("content", {}).get("parts") or []
    text_out = "".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip()
    if not text_out:
        raise RuntimeError("Gemini returned an empty response.")
    return text_out


def _parse_datetime(dt_str: str | None) -> datetime | None:
    if not dt_str:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(dt_str.strip(), fmt)
        except ValueError:
            continue
    return None


def _get_task_by_id(task_id: int) -> dict[str, Any] | None:
    for t in get_all_tasks():
        if int(t["idpk"]) == int(task_id):
            return t
    return None


def _execute_task_action(task_row: dict[str, Any]) -> None:
    """Execute task: generate short text (<= 120 chars) and post to X if RAM session is set."""
    task_title = str(task_row["task"])
    tweet_text = task_title

    env_cfg = get_env()
    if env_cfg.get("api_key"):
        try:
            generated = _ask_gemini(
                prompt=(
                    f"Write a very short investment research post about this task: {task_title}\n"
                    "Strict rule: Total length must not exceed 115 characters including spaces and newlines. No intro."
                ),
                system_instruction="You are the InvestIQ assistant. Strictly respect character limits.",
            )
            generated = generated.strip()
            if 0 < len(generated) <= 120:
                tweet_text = generated
        except Exception:
            tweet_text = task_title[:120]
    else:
        tweet_text = task_title[:120]

    user_id = RAM_X_SESSION.get("user_id")
    token = RAM_X_SESSION.get("token")
    ct0 = RAM_X_SESSION.get("ct0")
    tx_id = RAM_X_SESSION.get("transaction_id")

    if user_id and token and ct0:
        res = send_post(
            user_id=user_id,
            token=token,
            ct0=ct0,
            text=tweet_text,
            transaction_id=tx_id or None,
        )
        add_message(text=tweet_text, time=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        print(f"\n[Agent #{task_row['idpk']}] Posted to X: {tweet_text!r} | resp={str(res)[:90]}")
    else:
        add_message(text=tweet_text, time=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        print(f"\n[Agent #{task_row['idpk']}] Saved locally (X RAM credentials missing): {tweet_text!r}")


# ==========================================
# 2. Background Agent Worker
# ==========================================
def _agent_worker(task_id: int, stop_event: threading.Event) -> None:
    current_task = _get_task_by_id(task_id)
    if not current_task:
        print(f"\n[Agent #{task_id}] Task not found. Canceled.")
        with AGENTS_LOCK:
            ACTIVE_AGENTS.pop(task_id, None)
        return

    ram_state: dict[str, Any] = {
        "task_id": task_id,
        "schedule_type": current_task.get("schedule_type"),
        "date": current_task.get("date"),
        "interval_minutes": current_task.get("interval_minutes"),
        "next_run": None,
    }

    now = datetime.now()
    if ram_state["schedule_type"] == "interval" and ram_state["interval_minutes"]:
        ram_state["next_run"] = now + timedelta(minutes=int(ram_state["interval_minutes"]))
    else:
        ram_state["next_run"] = _parse_datetime(ram_state["date"]) or now

    while not stop_event.is_set():
        # Re-check DB before running: cancel if deleted, reschedule if time changed
        latest = _get_task_by_id(task_id)
        if not latest:
            print(f"\n[Agent #{task_id}] Task deleted from DB -> Agent canceled automatically.")
            break

        new_type = latest.get("schedule_type")
        new_date = latest.get("date")
        new_interval = latest.get("interval_minutes")

        schedule_changed = (
            new_type != ram_state["schedule_type"]
            or new_date != ram_state["date"]
            or new_interval != ram_state["interval_minutes"]
        )
        if schedule_changed:
            ram_state["schedule_type"] = new_type
            ram_state["date"] = new_date
            ram_state["interval_minutes"] = new_interval
            if new_type == "interval" and new_interval:
                ram_state["next_run"] = datetime.now() + timedelta(minutes=int(new_interval))
            else:
                ram_state["next_run"] = _parse_datetime(new_date)
            print(f"\n[Agent #{task_id}] Schedule updated -> Next run: {ram_state['next_run']}")

        next_run: datetime | None = ram_state["next_run"]
        current_time = datetime.now()

        if next_run and current_time >= next_run:
            if not _get_task_by_id(task_id):
                print(f"\n[Agent #{task_id}] Task deleted before execution -> Canceled.")
                break

            try:
                _execute_task_action(latest)
            except Exception as exc:
                print(f"\n[Agent #{task_id}] Execution error: {exc}")

            if ram_state["schedule_type"] == "interval" and ram_state["interval_minutes"]:
                ram_state["next_run"] = datetime.now() + timedelta(minutes=int(ram_state["interval_minutes"]))
            else:
                print(f"\n[Agent #{task_id}] One-time task completed.")
                break

        stop_event.wait(1.0)

    with AGENTS_LOCK:
        ACTIVE_AGENTS.pop(task_id, None)


def start_agent_for_task(task_id: int) -> None:
    with AGENTS_LOCK:
        if task_id in ACTIVE_AGENTS:
            print(f"Agent is already running for Task #{task_id}.")
            return
        stop_event = threading.Event()
        thread = threading.Thread(target=_agent_worker, args=(task_id, stop_event), daemon=True)
        ACTIVE_AGENTS[task_id] = {"stop_event": stop_event, "thread": thread}
        thread.start()
    print(f"Agent activated in RAM for Task #{task_id}.")


def stop_agent_for_task(task_id: int) -> None:
    with AGENTS_LOCK:
        entry = ACTIVE_AGENTS.get(task_id)
        if not entry:
            print(f"No active agent found for Task #{task_id}.")
            return
        entry["stop_event"].set()
    print(f"Agent stopped for Task #{task_id}.")


# ==========================================
# 3. CLI Menus
# ==========================================
def menu_chat_ai() -> None:
    print("\n--- Direct AI Chat (type 'exit' to go back) ---")
    while True:
        user_msg = input("You: ").strip()
        if not user_msg:
            continue
        if user_msg.lower() in ("exit", "quit", "0"):
            break
        try:
            reply = _ask_gemini(user_msg)
            print(f"AI: {reply}\n")
        except Exception as exc:
            print(f"Error: {exc}\n")


def menu_set_x_ram() -> None:
    print("\n--- Set X Credentials in RAM Only (Not saved to disk) ---")
    user_id = input("user_id: ").strip()
    token = input("auth_token (token): ").strip()
    ct0 = input("ct0 (x-csrf-token): ").strip()
    tx_id = input("x-client-transaction-id (optional, press Enter to skip): ").strip()

    if user_id:
        RAM_X_SESSION["user_id"] = user_id
    if token:
        RAM_X_SESSION["token"] = token
    if ct0:
        RAM_X_SESSION["ct0"] = ct0
    if tx_id:
        RAM_X_SESSION["transaction_id"] = tx_id

    print("X credentials updated in RAM successfully.")
    print(
        f"RAM Status -> user_id: {'SET' if RAM_X_SESSION['user_id'] else 'EMPTY'} | "
        f"token: {'SET' if RAM_X_SESSION['token'] else 'EMPTY'} | "
        f"ct0: {'SET' if RAM_X_SESSION['ct0'] else 'EMPTY'}"
    )


def menu_send_tweet() -> None:
    print("\n--- Send X Post (Max 120 chars) ---")
    user_id = RAM_X_SESSION.get("user_id") or input("user_id: ").strip()
    token = RAM_X_SESSION.get("token") or input("auth_token (token): ").strip()
    ct0 = RAM_X_SESSION.get("ct0") or input("ct0: ").strip()
    tx_id = RAM_X_SESSION.get("transaction_id") or input("transaction_id (optional): ").strip() or None

    print("Enter post text (type END on a new line to finish):")
    lines: list[str] = []
    while True:
        line = input()
        if line == "END":
            break
        lines.append(line)
    text = "\n".join(lines)

    if len(text) > 120:
        print(f"Rejected: Text length is {len(text)} chars (spaces & \\n included). Max allowed is 120.")
        return

    try:
        res = send_post(
            user_id=user_id,
            token=token,
            ct0=ct0,
            text=text,
            transaction_id=tx_id,
        )
        add_message(text=text, time=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        print("Tweet posted and saved to messages table.")
        print(json.dumps(res, ensure_ascii=False)[:400])
    except Exception as exc:
        print(f"Failed to send post: {exc}")


def menu_tasks() -> None:
    while True:
        print("\n=== Tasks Menu ===")
        print("1. Add Task")
        print("2. Delete Task")
        print("3. Update Task")
        print("4. List All Tasks")
        print("0. Back")
        choice = input("Choose: ").strip()

        if choice == "1":
            task_name = input("Task description: ").strip()
            if not task_name:
                print("Task description is required.")
                continue
            print("Schedule type: 1 = Specific date/time (once) | 2 = Repeat every X minutes (interval)")
            stype_in = input("Choose (1 or 2): ").strip()
            try:
                if stype_in == "2":
                    mins = int(input("Every how many minutes? (e.g., 1, 20, 50): ").strip())
                    tid = add_task(task=task_name, schedule_type="interval", interval_minutes=mins)
                else:
                    dt_val = input("Enter date & time (YYYY-MM-DD HH:MM:SS): ").strip()
                    tid = add_task(task=task_name, schedule_type="once", date=dt_val)
                print(f"Task added successfully with idpk={tid}.")
            except Exception as exc:
                print(f"Error adding task: {exc}")

        elif choice == "2":
            tasks = get_all_tasks()
            for t in tasks:
                print(t)
            try:
                tid = int(input("Enter task idpk to delete: ").strip())
                if delete_task(tid):
                    stop_agent_for_task(tid)
                    print(f"Task #{tid} deleted and its agent stopped (if active).")
                else:
                    print("Task not found.")
            except ValueError:
                print("Invalid ID.")

        elif choice == "3":
            tasks = get_all_tasks()
            for t in tasks:
                print(t)
            try:
                tid = int(input("Enter task idpk to update: ").strip())
            except ValueError:
                print("Invalid ID.")
                continue

            new_task = input("New task text (Enter to keep): ").strip() or None
            new_type = input("New schedule type (once / interval, Enter to keep): ").strip() or None
            new_date = input("New date & time YYYY-MM-DD HH:MM:SS (Enter to keep): ").strip() or None
            interval_str = input("New interval minutes (Enter to keep): ").strip()
            new_interval = int(interval_str) if interval_str.isdigit() else None

            if update_task(
                idpk=tid,
                task=new_task,
                schedule_type=new_type,
                date=new_date,
                interval_minutes=new_interval,
            ):
                print(f"Task #{tid} updated (active agent will auto-sync schedule before running).")
            else:
                print("Update failed or task not found.")

        elif choice == "4":
            tasks = get_all_tasks()
            if not tasks:
                print("No tasks found.")
            else:
                for t in tasks:
                    print(t)

        elif choice == "0":
            break
        else:
            print("Invalid option.")


def menu_agent() -> None:
    while True:
        print("\n=== Agent Activation Menu ===")
        tasks = get_all_tasks()
        if not tasks:
            print("No tasks in DB. Add a task first from Tasks Menu.")
            return
        for t in tasks:
            active_tag = "[ACTIVE IN RAM]" if t["idpk"] in ACTIVE_AGENTS else "[STOPPED]"
            print(
                f"ID: {t['idpk']} {active_tag} | Task: {t['task']} | "
                f"Type: {t['schedule_type']} | Date: {t['date']} | Every: {t['interval_minutes']} min"
            )
        print("1. Activate Agent for Task (ID)")
        print("2. Stop Agent for Task (ID)")
        print("0. Back")
        ch = input("Choose: ").strip()

        if ch == "1":
            try:
                tid = int(input("Enter Task ID to activate agent: ").strip())
                if not _get_task_by_id(tid):
                    print("Task not found.")
                    continue
                start_agent_for_task(tid)
            except ValueError:
                print("Invalid ID.")
        elif ch == "2":
            try:
                tid = int(input("Enter Task ID to stop agent: ").strip())
                stop_agent_for_task(tid)
            except ValueError:
                print("Invalid ID.")
        elif ch == "0":
            break


def menu_env() -> None:
    while True:
        print("\n=== ENV Menu (Gemini API Key & Model) ===")
        print("1. Add API Key & Model")
        print("2. Update API Key")
        print("3. Update Model")
        print("4. Show Current ENV")
        print("0. Back")
        ch = input("Choose: ").strip()

        if ch == "1":
            api_key = input("Enter GEMINI_API_KEY: ").strip()
            model = input("Enter model name (default: gemini-2.5-flash): ").strip() or "gemini-2.5-flash"
            try:
                save_env(api_key=api_key, model=model)
                print("API Key and Model saved to .env.")
            except Exception as exc:
                print(f"Error: {exc}")
        elif ch == "2":
            api_key = input("Enter new GEMINI_API_KEY: ").strip()
            try:
                update_api_key(api_key=api_key)
                print("API Key updated.")
            except Exception as exc:
                print(f"Error: {exc}")
        elif ch == "3":
            model = input("Enter new model name: ").strip()
            try:
                update_model(model=model)
                print("Model updated.")
            except Exception as exc:
                print(f"Error: {exc}")
        elif ch == "4":
            print(get_env())
        elif ch == "0":
            break


def main() -> None:
    init_db()
    while True:
        print("\n===============================")
        print("        InvestIQ - CLI")
        print("===============================")
        print("1. Chat with AI directly")
        print("2. Set X credentials in RAM (not saved to disk)")
        print("3. Send X post (Tweet)")
        print("4. Tasks Menu")
        print("5. Activate Agent")
        print("6. ENV Menu")
        print("0. Exit")

        choice = input("Select an option: ").strip()
        if choice == "1":
            menu_chat_ai()
        elif choice == "2":
            menu_set_x_ram()
        elif choice == "3":
            menu_send_tweet()
        elif choice == "4":
            menu_tasks()
        elif choice == "5":
            menu_agent()
        elif choice == "6":
            menu_env()
        elif choice == "0":
            with AGENTS_LOCK:
                for entry in ACTIVE_AGENTS.values():
                    entry["stop_event"].set()
            print("Goodbye.")
            break
        else:
            print("Invalid option.")


if __name__ == "__main__":
    main()