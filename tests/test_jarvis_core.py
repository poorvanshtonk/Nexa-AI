import os
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "server"))

from persona import build_system_prompt  # noqa: E402
from router import route_message  # noqa: E402
from services import agent_service  # noqa: E402
from services import model_registry  # noqa: E402
from tools import registry  # noqa: E402
from tools import weather_tool  # noqa: E402


class PersonaTests(unittest.TestCase):
    def test_persona_contains_identity_and_user_context(self):
        prompt = build_system_prompt("Poorvansh", "Mumbai")
        self.assertIn("Nexa", prompt)
        self.assertIn("JARVIS", prompt)
        self.assertIn("Poorvansh", prompt)
        self.assertIn("Mumbai", prompt)
        self.assertIn("tools", prompt.lower())

    def test_persona_without_context_is_valid(self):
        prompt = build_system_prompt()
        self.assertNotIn("Context about the user", prompt)
        self.assertTrue(prompt.strip())


class ToolRegistryTests(unittest.TestCase):
    def test_builtin_schemas_are_ollama_compatible(self):
        schemas = registry.get_tool_schemas()
        names = {schema["function"]["name"] for schema in schemas}
        self.assertEqual(names, {"get_datetime", "get_weather", "search_web"})
        for schema in schemas:
            self.assertEqual(schema["type"], "function")
            self.assertIn("description", schema["function"])
            self.assertIn("parameters", schema["function"])

    def test_structured_tool_execution(self):
        result = registry.execute_tool("get_weather", {"city": "London"})
        # The network may be unavailable; status must be well-formed either way.
        self.assertEqual(result.name, "get_weather")
        self.assertIn(result.status, {"succeeded", "failed"})
        self.assertIsInstance(result.output, str)

    def test_missing_required_argument_is_reported(self):
        result = registry.execute_tool("search_web", {})
        self.assertEqual(result.status, "failed")
        self.assertIn("query", result.output)

    def test_unknown_tool_and_registration_extension_point(self):
        self.assertEqual(registry.execute_tool("mcp_tool", {}).status, "failed")
        definition = registry.ToolDefinition(
            name="mcp_tool",
            display_name="MCP Tool",
            category="external",
            description="A future MCP-provided tool",
            parameters={"type": "object", "properties": {}, "required": []},
            handler=lambda: "mcp works",
        )
        registry.register_tool(definition)
        try:
            self.assertEqual(registry.execute_tool("mcp_tool", {}).output, "mcp works")
            self.assertIn("mcp_tool", {t["function"]["name"] for t in registry.get_tool_schemas()})
        finally:
            registry._REGISTRY.pop("mcp_tool", None)
            registry.TOOL_SCHEMAS = registry.get_tool_schemas()


class WeatherContextTests(unittest.TestCase):
    def test_weather_tool_uses_saved_city_when_model_omits_it(self):
        with patch.object(registry, "fetch_weather", return_value="sunny") as fetch_mock:
            result = registry.execute_tool("get_weather", {}, context={"city": "Mumbai"})
        self.assertEqual(result.status, "succeeded")
        self.assertEqual(result.output, "sunny")
        fetch_mock.assert_called_once_with("Mumbai")

    def test_weather_tool_explicit_city_wins(self):
        with patch.object(registry, "fetch_weather", return_value="rainy") as fetch_mock:
            result = registry.execute_tool(
                "get_weather", {"city": "London"}, context={"city": "Mumbai"}
            )
        self.assertEqual(result.status, "succeeded")
        fetch_mock.assert_called_once_with("London")

    def test_weather_tool_without_any_location_never_asks_for_coordinates(self):
        result = registry.execute_tool("get_weather", {}, context={})
        self.assertEqual(result.status, "succeeded")
        self.assertIn("detect your location", result.output)

    def test_keyword_fallback_uses_saved_city(self):
        with patch.object(weather_tool, "fetch_weather", return_value="clear") as fetch_mock:
            reply = route_message("what is the weather like right now", default_city="Mumbai")
        self.assertEqual(reply, "clear")
        fetch_mock.assert_called_once_with("Mumbai")


class AgentLoopTests(unittest.TestCase):
    def test_tool_call_is_executed_and_fed_back_to_model(self):
        tool_call = SimpleNamespace(
            function=SimpleNamespace(name="get_datetime", arguments={})
        )
        first = {
            "message": {
                "role": "assistant",
                "content": "",
                "tool_calls": [tool_call],
            }
        }
        second = {"message": {"role": "assistant", "content": "It is 18:30."}}

        tool_result = registry.ToolResult(
            name="get_datetime",
            arguments={},
            output="Current date and time: Tuesday",
            status="succeeded",
        )
        with patch.object(agent_service.ollama, "chat", side_effect=[first, second]) as chat_mock, \
             patch.object(agent_service, "execute_tool", return_value=tool_result) as execute_mock:
            result = agent_service.run_agent(
                "What time is it?",
                history_items=[{"role": "user", "content": "hi"}],
                model_name="qwen2.5:7b",
                user_name="Poorvansh",
                user_city="Mumbai",
            )

        self.assertEqual(result.reply, "It is 18:30.")
        self.assertEqual(result.source, "agent")
        self.assertEqual(len(result.tool_results), 1)
        execute_mock.assert_called_once_with("get_datetime", {}, context={"city": "Mumbai"})
        self.assertEqual(chat_mock.call_count, 2)
        self.assertIn("tools", chat_mock.call_args_list[0].kwargs)
        self.assertIn("tools", chat_mock.call_args_list[1].kwargs)
        second_messages = chat_mock.call_args_list[1].kwargs["messages"]
        self.assertTrue(any(m.get("role") == "tool" for m in second_messages))
        self.assertIn("Poorvansh", second_messages[0]["content"])

    def test_agent_degrades_to_keyword_tool_when_tools_unsupported(self):
        with patch.object(agent_service.ollama, "chat", side_effect=RuntimeError("no tools")), \
             patch.object(agent_service, "route_message", return_value="Current time: 10:00 AM"):
            result = agent_service.run_agent("what time is it", model_name="qwen2.5:7b")
        self.assertEqual(result.source, "tool")
        self.assertEqual(result.reply, "Current time: 10:00 AM")

    def test_agent_degrades_to_plain_chat(self):
        with patch.object(agent_service.ollama, "chat", side_effect=RuntimeError("offline")), \
             patch.object(agent_service, "route_message", return_value=None), \
             patch.object(agent_service, "generate_reply", return_value="Plain reply") as reply_mock:
            result = agent_service.run_agent("hello", model_name="llama3:latest")
        self.assertEqual(result.source, "ollama")
        self.assertEqual(result.reply, "Plain reply")
        self.assertEqual(reply_mock.call_args.kwargs["model_name"], "llama3:latest")


class ModelRegistryTests(unittest.TestCase):
    def test_parse_model_name(self):
        self.assertEqual(model_registry.parse_model_name("qwen2.5:7b"), ("qwen2.5", "7b"))
        self.assertEqual(model_registry.parse_model_name("llama3"), ("llama3", "latest"))

    def test_discover_models_handles_offline_ollama(self):
        with patch.object(model_registry.ollama, "list", side_effect=OSError("offline")):
            self.assertEqual(model_registry.discover_installed_models(), [])

    def test_discover_models_parses_installed_models(self):
        listing = SimpleNamespace(
            models=[
                SimpleNamespace(
                    model="qwen2.5:7b",
                    digest="abc",
                    size=100,
                    modified_at="2026-01-01",
                    details=SimpleNamespace(
                        family="qwen2", parameter_size="7.6B", quantization_level="Q4_K_M"
                    ),
                )
            ]
        )
        with patch.object(model_registry.ollama, "list", return_value=listing):
            discovered = model_registry.discover_installed_models()
        self.assertEqual(len(discovered), 1)
        self.assertEqual(discovered[0]["full_name"], "qwen2.5:7b")
        self.assertEqual(discovered[0]["parameter_size"], "7.6B")

    def test_resolve_model_falls_back_to_default(self):
        installed = [{"full_name": "qwen2.5:7b", "model_name": "qwen2.5", "model_version": "7b"}]
        with patch.object(model_registry, "discover_installed_models", return_value=installed), \
             patch.object(model_registry, "sync_installed_models"), \
             patch.object(model_registry, "ModelRepository") as repo_cls:
            repo_cls.return_value.get_by_identity.return_value = None
            resolved = model_registry.resolve_model(object(), "not-installed:9b")
        self.assertTrue(resolved.fallback)
        self.assertEqual(resolved.name, "qwen2.5:7b")

    def test_available_models_offline_returns_configured_default(self):
        with patch.object(model_registry, "discover_installed_models", return_value=[]):
            payload = model_registry.available_models(object())
        self.assertFalse(payload["ollama_reachable"])
        self.assertEqual(payload["default"], "qwen2.5:7b")
        self.assertEqual(payload["models"][0]["name"], "qwen2.5:7b")


if __name__ == "__main__":
    unittest.main()
