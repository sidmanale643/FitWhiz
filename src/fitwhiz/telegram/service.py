"""Telegram channel behavior, durable state, and profile setup flow."""

import hmac
import json
import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from urllib.parse import parse_qsl
from uuid import UUID, uuid4, uuid5, NAMESPACE_URL

from pydantic import ValidationError

from fitwhiz.agent import AgentResult, FitWhizAgent
from fitwhiz.config import Settings
from fitwhiz.db import Database
from fitwhiz.models.api import ProfileSetupRequest
from fitwhiz.models.domain import ProfileSetupPendingAction
from fitwhiz.services.confirmation import ConfirmationEngine
from fitwhiz.services.dashboard import DashboardService
from fitwhiz.services.exercise_catalog import ExerciseCatalogStore
from fitwhiz.services.profile_targets import ProfileTargetService
from fitwhiz.telegram.client import TelegramClient

logger = logging.getLogger(__name__)
OWNER_NAMESPACE = uuid5(NAMESPACE_URL, "fitwhiz:telegram")
STALE_RECEIPT_AFTER = timedelta(minutes=2)
WEB_APP_AUTH_MAX_AGE = timedelta(hours=1)


@dataclass
class BotReply:
    text: str
    keyboard: list[list[dict[str, object]]] | None = None
    reply_keyboard: list[list[dict[str, object]]] | None = None


class TelegramStore:
    def __init__(self, database: Database) -> None:
        self.database = database

    @staticmethod
    def now() -> str:
        return datetime.now(UTC).isoformat()

    def claim_update(self, update_id: int) -> bool:
        now = datetime.now(UTC)
        with self.database.transaction() as conn:
            row = conn.execute("SELECT status,received_at FROM telegram_update_receipts WHERE update_id=?", (update_id,)).fetchone()
            if row is None:
                conn.execute("INSERT INTO telegram_update_receipts(update_id,status,received_at) VALUES (?, 'processing', ?)", (update_id, now.isoformat()))
                return True
            if row["status"] in {"failed"} or (row["status"] == "processing" and datetime.fromisoformat(row["received_at"]) < now - STALE_RECEIPT_AFTER):
                conn.execute("UPDATE telegram_update_receipts SET status='processing',received_at=?,completed_at=NULL WHERE update_id=?", (now.isoformat(), update_id))
                return True
        return False

    def complete_update(self, update_id: int) -> None:
        with self.database.transaction() as conn:
            conn.execute("UPDATE telegram_update_receipts SET status='completed',completed_at=? WHERE update_id=?", (self.now(), update_id))

    def fail_update(self, update_id: int) -> None:
        with self.database.transaction() as conn:
            conn.execute("UPDATE telegram_update_receipts SET status='failed' WHERE update_id=?", (update_id,))

    def owner(self) -> tuple[str, UUID] | None:
        with self.database.transaction() as conn:
            row = conn.execute("SELECT telegram_user_id,fitwhiz_user_id FROM telegram_accounts LIMIT 1").fetchone()
        return (row["telegram_user_id"], UUID(row["fitwhiz_user_id"])) if row else None

    def user(self, telegram_user_id: str) -> UUID | None:
        with self.database.transaction() as conn:
            row = conn.execute("SELECT fitwhiz_user_id FROM telegram_accounts WHERE telegram_user_id=?", (telegram_user_id,)).fetchone()
        return UUID(row["fitwhiz_user_id"]) if row else None

    def claim_owner(self, telegram_user_id: str) -> UUID | None:
        user_id = uuid5(OWNER_NAMESPACE, f"user:{telegram_user_id}")
        with self.database.transaction() as conn:
            existing = conn.execute("SELECT telegram_user_id FROM telegram_accounts LIMIT 1").fetchone()
            if existing and existing["telegram_user_id"] != telegram_user_id:
                return None
            conn.execute("INSERT OR IGNORE INTO users(id,created_at) VALUES (?,?)", (str(user_id), self.now()))
            conn.execute("INSERT OR IGNORE INTO telegram_accounts(telegram_user_id,fitwhiz_user_id,authorized_at) VALUES (?,?,?)", (telegram_user_id, str(user_id), self.now()))
        return user_id

    def session(self, chat_id: str) -> UUID | None:
        with self.database.transaction() as conn:
            row = conn.execute("SELECT session_id FROM telegram_chat_sessions WHERE chat_id=?", (chat_id,)).fetchone()
        return UUID(row["session_id"]) if row else None

    def set_session(self, chat_id: str, telegram_user_id: str, user_id: UUID, session_id: UUID) -> None:
        with self.database.transaction() as conn:
            conn.execute(
                "INSERT INTO telegram_chat_sessions(chat_id,telegram_user_id,fitwhiz_user_id,session_id,updated_at) VALUES (?,?,?,?,?) "
                "ON CONFLICT(chat_id) DO UPDATE SET session_id=excluded.session_id,updated_at=excluded.updated_at",
                (chat_id, telegram_user_id, str(user_id), str(session_id), self.now()),
            )

    def flow(self, telegram_user_id: str) -> dict[str, object] | None:
        with self.database.transaction() as conn:
            row = conn.execute("SELECT flow_id,chat_id,step,draft_json FROM telegram_profile_flows WHERE telegram_user_id=?", (telegram_user_id,)).fetchone()
        if not row:
            return None
        return {"flow_id": row["flow_id"], "chat_id": row["chat_id"], "step": row["step"], "draft": json.loads(row["draft_json"])}

    def start_flow(self, telegram_user_id: str, chat_id: str) -> dict[str, object]:
        flow = {"flow_id": str(uuid4()), "chat_id": chat_id, "step": "display_name", "draft": {}}
        with self.database.transaction() as conn:
            conn.execute(
                "INSERT INTO telegram_profile_flows(telegram_user_id,chat_id,flow_id,step,draft_json,updated_at) VALUES (?,?,?,?,?,?) "
                "ON CONFLICT(telegram_user_id) DO UPDATE SET chat_id=excluded.chat_id,flow_id=excluded.flow_id,step=excluded.step,draft_json=excluded.draft_json,updated_at=excluded.updated_at",
                (telegram_user_id, chat_id, flow["flow_id"], flow["step"], "{}", self.now()),
            )
        return flow

    def save_flow(self, telegram_user_id: str, flow: dict[str, object]) -> None:
        with self.database.transaction() as conn:
            conn.execute("UPDATE telegram_profile_flows SET step=?,draft_json=?,updated_at=? WHERE telegram_user_id=?", (flow["step"], json.dumps(flow["draft"]), self.now(), telegram_user_id))

    def delete_flow(self, telegram_user_id: str) -> None:
        with self.database.transaction() as conn:
            conn.execute("DELETE FROM telegram_profile_flows WHERE telegram_user_id=?", (telegram_user_id,))

    def create_interaction(self, telegram_user_id: str, chat_id: str, payload: dict[str, object]) -> str:
        key = uuid4().hex[:16]
        with self.database.transaction() as conn:
            conn.execute("INSERT INTO telegram_interactions(interaction_key,telegram_user_id,chat_id,payload_json,created_at) VALUES (?,?,?,?,?)", (key, telegram_user_id, chat_id, json.dumps(payload), self.now()))
        return key

    def consume_interaction(self, key: str, telegram_user_id: str, chat_id: str) -> dict[str, object] | None:
        with self.database.transaction() as conn:
            row = conn.execute("SELECT payload_json,consumed_at FROM telegram_interactions WHERE interaction_key=? AND telegram_user_id=? AND chat_id=?", (key, telegram_user_id, chat_id)).fetchone()
            if not row or row["consumed_at"]:
                return None
            conn.execute("UPDATE telegram_interactions SET consumed_at=? WHERE interaction_key=?", (self.now(), key))
        return json.loads(row["payload_json"])


class TelegramService:
    def __init__(
        self,
        settings: Settings,
        database: Database,
        agent: FitWhizAgent,
        confirmations: ConfirmationEngine,
        exercise_catalog: ExerciseCatalogStore,
    ) -> None:
        self.settings = settings
        self.store = TelegramStore(database)
        self.agent = agent
        self.confirmations = confirmations
        self.exercise_catalog = exercise_catalog
        self.dashboard = DashboardService(database, settings.timezone_info())
        self.profile_targets = ProfileTargetService(database)

    def verify_secret(self, supplied: str | None) -> bool:
        _, _, secret, _ = self.settings.require_telegram()
        return supplied is not None and hmac.compare_digest(supplied, secret)

    def client(self) -> TelegramClient:
        token, _, _, _ = self.settings.require_telegram()
        return TelegramClient(token)

    def mini_app_user(self, init_data: str) -> UUID:
        """Validate Telegram Mini App init data and return its authorized FitWhiz user."""
        token, _, _, _ = self.settings.require_telegram()
        pairs = parse_qsl(init_data, keep_blank_values=True)
        if not pairs or len({key for key, _ in pairs}) != len(pairs):
            raise PermissionError("Invalid Mini App credentials")
        values = dict(pairs)
        supplied_hash = values.pop("hash", None)
        auth_date = values.get("auth_date")
        user_json = values.get("user")
        if not supplied_hash or not auth_date or not user_json:
            raise PermissionError("Invalid Mini App credentials")
        try:
            authenticated_at = datetime.fromtimestamp(int(auth_date), UTC)
            telegram_user = json.loads(user_json)
            telegram_user_id = str(telegram_user["id"])
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as error:
            raise PermissionError("Invalid Mini App credentials") from error
        now = datetime.now(UTC)
        if authenticated_at > now + timedelta(minutes=5) or now - authenticated_at > WEB_APP_AUTH_MAX_AGE:
            raise PermissionError("Mini App credentials have expired")
        data_check_string = "\n".join(f"{key}={value}" for key, value in sorted(values.items()))
        secret_key = hmac.new(b"WebAppData", token.encode(), sha256).digest()
        expected_hash = hmac.new(secret_key, data_check_string.encode(), sha256).hexdigest()
        if not hmac.compare_digest(supplied_hash, expected_hash):
            raise PermissionError("Invalid Mini App credentials")
        user_id = self.store.user(telegram_user_id)
        if user_id is None:
            raise PermissionError("Mini App access is not authorized")
        return user_id

    def mini_app_url(self) -> str:
        _, _, _, base_url = self.settings.require_telegram(require_base_url=True)
        assert base_url is not None
        return f"{base_url.rstrip('/')}/telegram/miniapp/exercises"

    def public_url(self, relative_path: str) -> str:
        if relative_path.startswith("http"):
            return relative_path
        _, _, _, base_url = self.settings.require_telegram(require_base_url=True)
        assert base_url is not None
        return f"{base_url.rstrip('/')}{relative_path}"

    async def handle_update(self, update: object) -> None:
        if not isinstance(update, dict) or not isinstance(update.get("update_id"), int):
            return
        update_id = int(update["update_id"])
        if not self.store.claim_update(update_id):
            return
        try:
            await self._handle_claimed(update, str(update_id))
            self.store.complete_update(update_id)
            logger.info("telegram_update_completed update_id=%s", update_id)
        except Exception:
            self.store.fail_update(update_id)
            logger.exception("telegram_update_failed update_id=%s", update_id)
            raise

    async def _handle_claimed(self, update: dict[str, object], client_message_id: str) -> None:
        callback = update.get("callback_query")
        if isinstance(callback, dict):
            await self._handle_callback(callback, client_message_id)
            return
        message = update.get("message")
        if not isinstance(message, dict):
            return
        await self._handle_message(message, client_message_id)

    @staticmethod
    def _private_actor(message: dict[str, object]) -> tuple[str, str, str] | None:
        chat = message.get("chat")
        sender = message.get("from")
        if not isinstance(chat, dict) or not isinstance(sender, dict) or chat.get("type") != "private":
            return None
        if not isinstance(chat.get("id"), int) or not isinstance(sender.get("id"), int):
            return None
        text = message.get("text")
        return str(chat["id"]), str(sender["id"]), text if isinstance(text, str) else ""

    async def _handle_message(self, message: dict[str, object], client_message_id: str) -> None:
        actor = self._private_actor(message)
        if not actor:
            return
        chat_id, telegram_user_id, text = actor
        web_app_data = message.get("web_app_data")
        if isinstance(web_app_data, dict):
            payload = web_app_data.get("data")
            if isinstance(payload, str):
                await self._handle_web_app_data(chat_id, telegram_user_id, payload)
            return
        if not text:
            return
        reply = await self._route(chat_id, telegram_user_id, text, client_message_id)
        if reply:
            await self.client().send_message(chat_id, reply.text, reply.keyboard, reply.reply_keyboard)

    async def _handle_web_app_data(self, chat_id: str, telegram_user_id: str, raw_payload: str) -> None:
        """Post a selected catalog GIF back to the private chat that opened the Mini App."""
        if self.store.user(telegram_user_id) is None:
            return
        try:
            payload = json.loads(raw_payload)
            exercise_id = payload.get("id") if isinstance(payload, dict) and payload.get("action") == "select_exercise" else None
            if not isinstance(exercise_id, str) or not exercise_id.isdigit() or len(exercise_id) > 20:
                raise ValueError("Invalid exercise selection")
            exercise = self.exercise_catalog.get(exercise_id)
            gif_url = exercise.get("gif_url")
            if not isinstance(gif_url, str):
                raise FileNotFoundError("The selected exercise GIF is unavailable")
            animation_url = self.public_url(gif_url)
        except (json.JSONDecodeError, LookupError, ValueError, FileNotFoundError):
            await self.client().send_message(chat_id, "That exercise GIF is unavailable. Please search again.")
            return
        except RuntimeError:
            await self.client().send_message(chat_id, "Exercise GIFs are unavailable because the public bot URL is not configured.")
            return
        metadata = " · ".join(str(value) for value in (exercise["equipment"], exercise["target"]) if value)
        caption = f"**{exercise['name']}**\n{metadata}\n© Gym visual — https://gymvisual.com/"
        await self.client().send_animation(chat_id, animation_url, caption)

    async def _handle_callback(self, callback: dict[str, object], client_message_id: str) -> None:
        callback_id = callback.get("id")
        message = callback.get("message")
        if not isinstance(callback_id, str) or not isinstance(message, dict):
            return
        actor = self._private_actor(message)
        sender = callback.get("from")
        if not actor or not isinstance(sender, dict) or not isinstance(sender.get("id"), int):
            return
        chat_id, _, _ = actor
        telegram_user_id = str(sender["id"])
        await self.client().answer_callback(callback_id)
        data = callback.get("data")
        if not isinstance(data, str):
            return
        text = self._callback_text(data, telegram_user_id, chat_id)
        if text is None:
            return
        reply = await self._route(chat_id, telegram_user_id, text, client_message_id)
        if reply:
            await self.client().send_message(chat_id, reply.text, reply.keyboard, reply.reply_keyboard)
        message_id = message.get("message_id")
        if isinstance(message_id, int):
            try:
                await self.client().clear_keyboard(chat_id, message_id)
            except Exception:
                logger.warning("telegram_callback_keyboard_clear_failed")

    def _callback_text(self, data: str, telegram_user_id: str, chat_id: str) -> str | None:
        if data.startswith("confirm:"):
            return f"confirm {data.removeprefix('confirm:')}"
        if data.startswith("cancel:"):
            return f"cancel {data.removeprefix('cancel:')}"
        if data.startswith("choice:"):
            try:
                _, key, index = data.split(":", 2)
            except ValueError:
                return None
            item = self.store.consume_interaction(key, telegram_user_id, chat_id)
            if not item:
                return None
            options = item.get("options", [])
            try:
                return str(options[int(index)])
            except (IndexError, ValueError, TypeError):
                return None
        if data.startswith("profile:"):
            return f"__profile__:{data.removeprefix('profile:')}"
        return None

    async def _route(self, chat_id: str, telegram_user_id: str, text: str, client_message_id: str) -> BotReply | None:
        command, argument = _command(text)
        user_id = self.store.user(telegram_user_id)
        if user_id is None:
            if command != "/start":
                return BotReply("Access denied. Start with the configured invite code.")
            _, invite_code, _, _ = self.settings.require_telegram()
            if not argument or not hmac.compare_digest(argument, invite_code):
                return BotReply("Access denied.")
            user_id = self.store.claim_owner(telegram_user_id)
            if user_id is None:
                return BotReply("Access denied.")
            session_id = self.agent.create_session(user_id)
            self.store.set_session(chat_id, telegram_user_id, user_id, session_id)
            return BotReply("Welcome to FitWhiz. Send a meal or fitness question, use /exercises to search GIFs, or use /help.")

        session_id = self.store.session(chat_id)
        if session_id is None:
            session_id = self.agent.create_session(user_id)
            self.store.set_session(chat_id, telegram_user_id, user_id, session_id)
        if command == "/start":
            return BotReply("You are connected. Send a meal or fitness question, use /exercises to search GIFs, or use /help.")
        if command == "/help":
            return BotReply(
                "Send a fitness or food message, or use a command:\n\n"
                "/exercises — search exercise GIFs and post one here\n"
                "/today — view today’s totals\n"
                "/new — start a fresh chat\n"
                "/profile — set your targets\n"
                "/cancel — stop profile setup or discard a pending entry"
            )
        if command == "/exercises":
            try:
                mini_app_url = self.mini_app_url()
            except RuntimeError:
                return BotReply("Exercise search is unavailable because the public bot URL is not configured.")
            return BotReply(
                "Search the exercise catalog, then choose one to post its GIF here.",
                reply_keyboard=[[{"text": "Open exercise search", "web_app": {"url": mini_app_url}}]],
            )
        if command == "/new":
            new_session = self.agent.create_session(user_id)
            self.store.set_session(chat_id, telegram_user_id, user_id, new_session)
            return BotReply("Started a new FitWhiz conversation.")
        if command == "/today":
            return BotReply(self.dashboard.today_message(user_id))
        if command == "/profile":
            flow = self.store.start_flow(telegram_user_id, chat_id)
            return BotReply(_profile_prompt(str(flow["step"])))
        if command == "/cancel":
            if self.store.flow(telegram_user_id):
                self.store.delete_flow(telegram_user_id)
                return BotReply("Profile setup cancelled.")
            result = await self.agent.respond(user_id, "cancel", session_id, client_message_id, channel="telegram")
            return self._agent_reply(telegram_user_id, chat_id, result)

        flow = self.store.flow(telegram_user_id)
        if flow:
            return self._profile_reply(telegram_user_id, user_id, session_id, flow, text)
        result = await self.agent.respond(user_id, text, session_id, client_message_id, channel="telegram")
        return self._agent_reply(telegram_user_id, chat_id, result)

    def _agent_reply(self, telegram_user_id: str, chat_id: str, result: AgentResult) -> BotReply:
        keyboard = None
        if result.pending_action_id:
            action_id = str(result.pending_action_id)
            keyboard = [[{"text": "Confirm", "callback_data": f"confirm:{action_id}"}, {"text": "Cancel", "callback_data": f"cancel:{action_id}"}]]
        elif result.question and result.question.question_type == "multiple_choice":
            key = self.store.create_interaction(telegram_user_id, chat_id, {"options": result.question.options})
            keyboard = [[{"text": option, "callback_data": f"choice:{key}:{index}"}] for index, option in enumerate(result.question.options)]
        return BotReply(result.message, keyboard)

    def _profile_reply(self, telegram_user_id: str, user_id: UUID, session_id: UUID, flow: dict[str, object], text: str) -> BotReply:
        step = str(flow["step"])
        draft = dict(flow["draft"])
        value = text.removeprefix("__profile__:") if text.startswith("__profile__:") else text.strip()
        try:
            next_step = _apply_profile_step(step, draft, value)
        except ValueError as exc:
            return BotReply(f"{exc}\n\n{_profile_prompt(step)}", _profile_keyboard(step))
        if next_step:
            flow["step"] = next_step
            flow["draft"] = draft
            self.store.save_flow(telegram_user_id, flow)
            return BotReply(_profile_prompt(next_step), _profile_keyboard(next_step))
        try:
            setup = ProfileSetupRequest.model_validate(draft)
            profile, calculated, target = self.profile_targets.prepare(setup)
        except (ValidationError, ValueError) as exc:
            message = exc.errors()[0]["msg"] if isinstance(exc, ValidationError) else str(exc)
            return BotReply(f"Please correct the profile details: {message}")
        action = ProfileSetupPendingAction(profile=profile, target=target, measured_on=datetime.now(self.settings.timezone_info()).date())
        try:
            action_id, _ = self.confirmations.draft(user_id, session_id, action, f"profile:{flow['flow_id']}")
        except ValueError as exc:
            return BotReply(str(exc))
        self.store.delete_flow(telegram_user_id)
        summary = (
            f"Profile ready: BMI {calculated.bmi:.1f}, target {calculated.target_calories} kcal/day, "
            f"protein {calculated.protein_g}g, carbs {calculated.carbs_g}g, fat {calculated.fat_g}g.\n"
            "Confirm to save your profile, targets, and starting weight."
        )
        return BotReply(summary, [[{"text": "Confirm", "callback_data": f"confirm:{action_id}"}, {"text": "Cancel", "callback_data": f"cancel:{action_id}"}]])


def _command(text: str) -> tuple[str | None, str]:
    parts = text.strip().split(maxsplit=1)
    if not parts or not parts[0].startswith("/"):
        return None, ""
    return parts[0].split("@", 1)[0].lower(), parts[1].strip() if len(parts) > 1 else ""


def _profile_prompt(step: str) -> str:
    return {
        "display_name": "Profile setup: what name should I use? Send /skip to leave it blank.",
        "age_years": "What is your age in years?",
        "calculation_sex": "Select the sex to use for calorie calculations.",
        "height_cm": "What is your height in centimetres?",
        "current_weight_kg": "What is your current weight in kilograms?",
        "goal_weight_kg": "What is your goal weight in kilograms? Send /skip if you do not have one.",
        "weekly_weight_change_kg": "Select your desired weekly weight change.",
        "main_goal": "What is your main goal? For example, lose fat, gain muscle, or maintain fitness.",
        "activity_level": "Select your usual activity level.",
        "lists": "Optional details in one message: diet: vegetarian, vegan; allergies: peanuts; injuries: knee pain; equipment: dumbbells. Send /skip for none.",
    }[step]


def _profile_keyboard(step: str) -> list[list[dict[str, str]]] | None:
    options = {
        "calculation_sex": [("Female", "sex:female"), ("Male", "sex:male")],
        "weekly_weight_change_kg": [("Lose 0.5 kg", "rate:-0.5"), ("Lose 0.25 kg", "rate:-0.25"), ("Maintain", "rate:0"), ("Gain 0.25 kg", "rate:0.25"), ("Gain 0.5 kg", "rate:0.5")],
        "activity_level": [("Sedentary", "activity:sedentary"), ("Light", "activity:light"), ("Moderate", "activity:moderate"), ("Very active", "activity:very_active")],
    }.get(step)
    return [[{"text": label, "callback_data": f"profile:{value}"}] for label, value in options] if options else None


def _apply_profile_step(step: str, draft: dict[str, object], raw: str) -> str | None:
    if step == "display_name":
        draft[step] = None if raw == "/skip" else raw
        return "age_years"
    if step == "age_years":
        draft[step] = int(raw)
        return "calculation_sex"
    if step == "calculation_sex":
        if raw not in {"sex:female", "sex:male"}:
            raise ValueError("Use one of the buttons.")
        draft[step] = raw.split(":", 1)[1]
        return "height_cm"
    if step in {"height_cm", "current_weight_kg"}:
        draft[step] = float(raw)
        return "current_weight_kg" if step == "height_cm" else "goal_weight_kg"
    if step == "goal_weight_kg":
        draft[step] = None if raw == "/skip" else float(raw)
        return "weekly_weight_change_kg"
    if step == "weekly_weight_change_kg":
        if not raw.startswith("rate:"):
            raise ValueError("Use one of the buttons.")
        draft[step] = float(raw.split(":", 1)[1])
        return "main_goal"
    if step == "main_goal":
        draft[step] = raw
        return "activity_level"
    if step == "activity_level":
        if not raw.startswith("activity:"):
            raise ValueError("Use one of the buttons.")
        draft[step] = raw.split(":", 1)[1]
        return "lists"
    if step == "lists":
        values = {"dietary_preferences": [], "allergies": [], "injuries": [], "equipment": []}
        if raw != "/skip":
            names = {"diet": "dietary_preferences", "allergies": "allergies", "injuries": "injuries", "equipment": "equipment"}
            for part in raw.split(";"):
                if ":" not in part:
                    raise ValueError("Use labelled lists separated by semicolons, or send /skip.")
                label, items = (piece.strip() for piece in part.split(":", 1))
                if label.casefold() not in names:
                    raise ValueError("Use only diet, allergies, injuries, and equipment labels.")
                values[names[label.casefold()]] = [item.strip() for item in items.split(",") if item.strip()]
        draft.update(values)
        return None
    raise ValueError("Profile setup is invalid. Start again with /profile.")
