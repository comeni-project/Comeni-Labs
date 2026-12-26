"""How the chat sums up a run of tool calls, one family per kind of work (audit 4, X10). Each
tool names its family; the page counts calls by family and says it in these words."""

from comeni_ai.agent.tools import ToolFamily

PIPELINE = ToolFamily(name="pipeline", one="looked at the pipeline", many="looked at the pipeline")
STEP = ToolFamily(name="step", one="read a step", many="read {n} steps")
DATA = ToolFamily(name="data", one="looked at your data", many="looked at your data")
REGISTRY = ToolFamily(name="registry", one="checked the registry", many="checked the registry")
READ = ToolFamily(name="read", one="read something", many="read {n} things")
VALUE = ToolFamily(name="value", one="set a value", many="set {n} values")
TOOL = ToolFamily(name="tool", one="chose a tool", many="chose {n} tools")
BUILD = ToolFamily(name="build", one="built the pipeline", many="built the pipeline")
COMPILE = ToolFamily(name="compile", one="compiled it to Nextflow", many="compiled it to Nextflow")
CHANGE = ToolFamily(name="change", one="made a change", many="made {n} changes")
NAME = ToolFamily(name="name", one="named the pipeline", many="named the pipeline")
ASK = ToolFamily(name="ask", one="asked you", many="asked you")
COMMAND = ToolFamily(name="command", one="suggested a command", many="suggested {n} commands")
TESTS = ToolFamily(name="tests", one="queued the tests", many="queued the tests")
