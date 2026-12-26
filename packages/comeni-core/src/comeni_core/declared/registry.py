"""The contract registry: what exists, what produces what, and which layer won."""

from collections.abc import Sequence
from pathlib import Path

from pydantic import BaseModel, PrivateAttr

from comeni_core.declared.contract import ModuleContract, fills
from comeni_core.declared.layered import (
    DeclaredKind,
    Displacement,
    Kind,
    Layer,
    Policy,
    Stacked,
    layers_of,
    stack,
)
from comeni_core.declared.vocabulary import Vocabulary
from comeni_core.spell.marks import LayerName


def module_key(contract_id: str) -> str:
    """A contract ID minus its version. Shadowing is decided on this, not the full ID."""
    return contract_id.rsplit("@", 1)[0]


STRUCTURAL_ROLES = frozenset({"splitting", "merging"})
"""Roles placed by the build around another step rather than routed (#466)."""


class Registry(BaseModel):
    contracts: dict[str, ModuleContract]
    _producing: tuple | None = PrivateAttr(default=None)
    """Each output type's producing contracts, worked out on the first `producers_of` (#590), with
    the `contracts` mapping it was built from. **Checked against that mapping on every use**:
    `model_copy` carries private attributes into the copy, so `with_contracts` would otherwise
    answer from its source's index, without the generated measuring steps."""

    displaced: list[Displacement] = []
    """Declarations removed by higher layers, including the preferred winning contract."""

    layer_of: dict[str, int] = {}
    """Map each surviving contract ID to its supplying layer index.

    Provenance stays on the registry rather than the content-addressed contract, so contract
    digests do not depend on checkout location.
    """

    layer_order: list[LayerName] = []
    """The stack's names, lowest first — for rendering a record, never for comparing."""

    @staticmethod
    def kind(vocab: Vocabulary) -> Kind[str, ModuleContract]:
        """How contracts are found, keyed and stacked.

        Contract storage uses full IDs, while displacement groups all versions under the
        versionless module key.
        """
        return Kind(
            DeclaredKind.CONTRACTS,
            parse=lambda path: [ModuleContract.load(path, vocab)],
            key=lambda contract: contract.id,
            group=lambda contract: module_key(contract.id),
            policy=Policy.DELETE_GROUP,
            # The same `(-priority, id)` order `producers_of` returns, so the record names
            # the contract routing will actually prefer.
            prefer=lambda contracts: min(contracts, key=lambda c: (-c.priority, c.id)),
        )

    @classmethod
    def of(cls, stacked: Stacked[str, ModuleContract], layers: Sequence[Layer]) -> "Registry":
        return cls(
            contracts=dict(stacked.entries),
            displaced=list(stacked.displaced),
            layer_of=dict(stacked.origin),
            layer_order=[layer.name for layer in layers],
        )

    def with_contracts(self, extra: Sequence[ModuleContract]) -> "Registry":
        """This registry plus contracts nothing declared: the generated measuring steps a build
        routes with (#465). They displace nothing, and an id already here is a defect."""
        clash = sorted({c.id for c in extra} & set(self.contracts))
        if clash:
            raise ValueError(f"generated contracts clash with declared ones: {', '.join(clash)}")
        return self.model_copy(update={"contracts": {**self.contracts,
                                                     **{c.id: c for c in extra}}})

    @classmethod
    def load(cls, layers: Path | Sequence[Path], vocab: Vocabulary) -> "Registry":
        """Load and stack contracts from one or more layer roots."""
        as_layers = layers_of(layers)
        return cls.of(stack(as_layers, cls.kind(vocab)), as_layers)

    def get(self, contract_id: str) -> ModuleContract:
        if contract_id not in self.contracts:
            raise KeyError(contract_id)
        return self.contracts[contract_id]

    def all(self) -> list[ModuleContract]:
        return sorted(self.contracts.values(), key=lambda c: c.id)

    def producers_of(self, type_id: str, states: frozenset[str]) -> list[ModuleContract]:
        # Deduplicated on contract id: a contract declaring several outputs of one type —
        # real `star/align` has three BAM outputs — otherwise appeared once per port, tied
        # with itself, and raised a tier-4 ambiguity a human had to clear between a thing
        # and itself.
        # A splitter or a merger makes its type from the same type, and is placed around the step
        # that needs it, never routed as a producer (#466): routed, a merger would gather the
        # whole study's items into one.
        if self._producing is None or self._producing[0] is not self.contracts:
            # Each type's (contract, port) pairs, in the order a scan of every contract met
            # them, so the filter below sees what it saw before (#590).
            producing: dict[str, list] = {}
            for contract in self.contracts.values():
                if STRUCTURAL_ROLES & set(contract.roles):
                    continue
                for port in contract.produces:
                    producing.setdefault(port.type_id, []).append((contract, port))
            self._producing = (self.contracts, producing)
        matches = {
            contract.id: contract
            for contract, port in self._producing[1].get(type_id, ())
            if fills(port.type_id, port.state, type_id, states)
        }
        return sorted(matches.values(), key=lambda c: (-c.priority, c.id))
