"""What a step's tool is called in the registry's `tool.yml`, for explaining a step."""


def tool_of(contract_id: str) -> str:
    """`nf-core/star/align@2.7.11b` → `nf-core/star`: the key `tool.yml` is declared under."""
    return "/".join(contract_id.split("@", 1)[0].split("/")[:2])
