import os
import sys
import unittest
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "server"))

# Import app after path setup
import server as server_module  # noqa: E402
from services.agent_service import AgentResult  # noqa: E402
from services.model_registry import ResolvedModel  # noqa: E402
from utils import auth as auth_module  # noqa: E402
from utils.auth import create_access_token  # noqa: E402


class FakeSession:
    def flush(self):
        return None


class FakeUser:
    def __init__(self):
        self.user_id = "11111111-1111-1111-1111-111111111111"
        self.name = "Test User"
        self.city = "Mumbai"

    def to_profile_dict(self):
        return {
            "user_id": self.user_id,
            "name": self.name,
            "email": None,
            "city": self.city,
            "created_at": None,
            "updated_at": None,
        }


class FakeConversation:
    def __init__(self, conversation_id="22222222-2222-2222-2222-222222222222", title="New chat"):
        self.conversation_id = conversation_id
        self.user_id = "11111111-1111-1111-1111-111111111111"
        self.model_id = None
        self.title = title
        self.is_archived = False
        self.created_at = None
        self.updated_at = None

    def to_dict(self, include_messages=False):
        data = {
            "conversation_id": self.conversation_id,
            "user_id": self.user_id,
            "model_id": self.model_id,
            "title": self.title,
            "is_archived": self.is_archived,
            "created_at": None,
            "updated_at": None,
        }
        if include_messages:
            data["messages"] = []
        return data


class FakeMessage:
    def __init__(self, message_id, conversation_id, role, content, order):
        self.message_id = message_id
        self.conversation_id = conversation_id
        self.role = role
        self.content = content
        self.message_order = order
        self.created_at = None


def _session_patch(target, session):
    return patch.object(target, "session_scope", side_effect=lambda: nullcontext(session))


def _user_repo_patch(target, user):
    return patch.object(
        target,
        "UserRepository",
        side_effect=lambda session: SimpleNamespace(
            get_by_id=lambda user_id: user,
            get_or_create_default_user=lambda: user,
        ),
    )


class ChatApiContractTests(unittest.TestCase):
    def setUp(self):
        self.fake_user = FakeUser()
        self.fake_session = FakeSession()
        self.fake_conv = FakeConversation()

        # Data routes are JWT-gated: authenticate every request in this suite.
        for auth_patch in (
            _session_patch(auth_module, self.fake_session),
            _user_repo_patch(auth_module, self.fake_user),
        ):
            auth_patch.start()
            self.addCleanup(auth_patch.stop)

        self.client = server_module.app.test_client()
        self.auth_headers = {
            "Authorization": f"Bearer {create_access_token(self.fake_user.user_id)}"
        }

    def test_chat_requires_auth(self):
        resp = self.client.post("/chat", json={"message": "hello"})
        self.assertEqual(resp.status_code, 401)
        self.assertFalse(resp.get_json().get("success", True))

    def test_data_routes_requires_auth(self):
        for path in ("/conversations", "/profile", "/preferences", "/models"):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 401)

    def test_chat_empty_message_validation(self):
        resp = self.client.post(
            "/chat", json={"message": "   "}, headers=self.auth_headers
        )
        self.assertEqual(resp.status_code, 400)
        data = resp.get_json()
        self.assertFalse(data.get("success", True))
        self.assertIn("message", data)

    def test_chat_invalid_conversation_uuid(self):
        resp = self.client.post(
            "/chat",
            json={"message": "hello", "conversation_id": "bad-id"},
            headers=self.auth_headers,
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn("error", resp.get_json())

    def test_chat_agent_path_success_response_shape(self):
        created_msgs = []

        def message_repo_factory(_session):
            counter = {"n": 0}

            def create(conversation_id, role, content, message_order=None):
                counter["n"] += 1
                msg = FakeMessage(
                    message_id=f"33333333-3333-3333-3333-33333333333{counter['n']}",
                    conversation_id=conversation_id,
                    role=role,
                    content=content,
                    order=counter["n"],
                )
                created_msgs.append(msg)
                return msg

            return SimpleNamespace(
                create=create,
                get_recent_history_items=lambda *args, **kwargs: [],
            )

        renamed = []
        conv_repo = SimpleNamespace(
            get_for_user=lambda *args, **kwargs: self.fake_conv,
            create=lambda *args, **kwargs: self.fake_conv,
            touch=lambda conversation: None,
            rename=lambda conversation, title: renamed.append(title),
        )
        agent_result = AgentResult(
            reply="Current time: 10:00 AM",
            source="agent",
            model="qwen2.5:7b",
            tool_results=[],
        )
        resolved = ResolvedModel(name="qwen2.5:7b", model_id=None, fallback=False)

        with _session_patch(server_module, self.fake_session), \
             _user_repo_patch(server_module, self.fake_user), \
             patch.object(server_module, "ConversationRepository", return_value=conv_repo), \
             patch.object(server_module, "MessageRepository", side_effect=message_repo_factory), \
             patch.object(server_module, "resolve_model", return_value=resolved), \
             patch.object(server_module, "run_agent", return_value=agent_result) as run_agent_mock:
            resp = self.client.post(
                "/chat",
                json={
                    "message": "what is the time",
                    "conversation_id": self.fake_conv.conversation_id,
                },
                headers=self.auth_headers,
            )

        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertTrue(data["success"])
        self.assertEqual(data["reply"], "Current time: 10:00 AM")
        self.assertEqual(data["conversation_id"], self.fake_conv.conversation_id)
        self.assertEqual(data["source"], "agent")
        self.assertEqual(data["model"], "qwen2.5:7b")
        self.assertIn("user_message", data)
        self.assertIn("assistant_message", data)
        self.assertEqual(len(created_msgs), 2)
        self.assertEqual(created_msgs[0].role, "user")
        self.assertEqual(created_msgs[1].role, "assistant")
        run_agent_mock.assert_called_once()
        self.assertEqual(run_agent_mock.call_args.kwargs["user_name"], "Test User")
        self.assertEqual(renamed, ["what is the time"])


    def test_backfill_titles_uses_first_user_message(self):
        stale = FakeConversation(title="New conversation")
        named = FakeConversation(title="Already named")
        renamed = []
        conv_repo = SimpleNamespace(rename=lambda conversation, title: renamed.append(title))
        msg_repo = SimpleNamespace(
            get_first_user_message=lambda conversation_id: SimpleNamespace(
                content="Old chat about CSS"
            )
        )
        server_module._backfill_titles(conv_repo, msg_repo, [stale, named])
        self.assertEqual(renamed, ["Old chat about CSS"])

    def test_backfill_skips_conversations_without_messages(self):
        stale = FakeConversation(title="New conversation")
        renamed = []
        conv_repo = SimpleNamespace(rename=lambda conversation, title: renamed.append(title))
        msg_repo = SimpleNamespace(get_first_user_message=lambda conversation_id: None)
        server_module._backfill_titles(conv_repo, msg_repo, [stale])
        self.assertEqual(renamed, [])


if __name__ == "__main__":
    unittest.main()
