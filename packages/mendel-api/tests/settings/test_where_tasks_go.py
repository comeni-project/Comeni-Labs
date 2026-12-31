"""Where each task's text goes, said under its row (#698): the same answer the calls take."""

from comeni_core.settings import Installation
from comeni_core.settings import catalogue as c
from mendel_api.services.models import goes_for


class Store:
    def __init__(self, values):
        self._values = values

    def values(self):
        return self._values

    def put(self, key, value, by):
        self._values[key] = value


LOCAL = {"name": "Local", "provider": "ollama", "server": "ollama",
         "endpoint": "http://ollama:11434", "key": None}
HOSTED = {"name": "OpenAI", "provider": "openai", "server": "hosted", "endpoint": "", "key": None}


def _inst(values, env=None):
    return Installation(c.CATALOGUE, Store(values), env or {})


def test_a_task_on_a_local_model_keeps_its_text_here():
    inst = _inst({"models.connections": [LOCAL],
                  "models.default": {"connection": "Local", "model": "qwen3:8b"}})
    assert goes_for(inst, c.MODEL_TALK) == "stays on this computer or your network"


def test_a_task_on_a_provider_says_which_one():
    inst = _inst({"models.connections": [LOCAL, HOSTED],
                  "models.default": {"connection": "Local", "model": "qwen3:8b"},
                  "models.want": {"connection": "OpenAI", "model": "openai/gpt-5"}})
    assert goes_for(inst, c.MODEL_WANT) == "goes to openai"
    assert goes_for(inst, c.MODEL_TALK) == "stays on this computer or your network"


def test_with_no_model_nothing_is_sent():
    assert goes_for(_inst({}), c.MODEL_TALK) == "no model yet: nothing is sent"


def test_a_task_that_is_off_until_chosen_says_so():
    inst = _inst({"models.connections": [LOCAL],
                  "models.default": {"connection": "Local", "model": "qwen3:8b"}})
    assert goes_for(inst, c.MODEL_FORGE_REVIEW) == "turned off: nothing is sent"


def test_the_environments_model_is_where_the_calls_go_when_nothing_is_chosen():
    env = {"COMENI_AI_MODEL": "ollama/qwen3:8b", "COMENI_AI_BASE_URL": "http://ollama:11434"}
    assert goes_for(_inst({}, env), c.MODEL_TALK) == "stays on this computer or your network"
