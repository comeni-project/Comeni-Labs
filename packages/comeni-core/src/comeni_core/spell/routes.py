"""Closed routes from resolved values to generated Nextflow emission sites."""

from collections.abc import Mapping
from enum import StrEnum
from typing import ClassVar

from comeni_core.diagnostics import coded
from comeni_core.spell.directives import LEGAL_DIRECTIVES, NEXTFLOW_VERSION, UNIT_TEMPLATES


class Via(StrEnum):
    """The emission site. Closed because each one needs its own code in the emitter."""

    EXT = "ext"
    """`process { withName: X { ext.<key> = … } }` — where nf-core modules read arguments."""
    META = "meta"
    """`channel.map { meta + [k: v], files }` — where a module reads a fact about the sample."""
    DIRECTIVE = "directive"
    """`process { withName: X { cpus = 12 } }` — resources and execution."""
    POSITIONAL = "positional"
    """A bare `val` in the module's input block — a value with **no name** at the call site.

    Used by modules whose call has an unnamed scalar slot. The slot is declared by
    `NfInput.param`; this enum identifies only the emission route.
    """


class ExtKey(StrEnum):
    """Which key inside the `ext` scope.

    `args` is read by all 10 vendored modules and `prefix` by 8. `args2` and `args3` are here on
    **nf-core convention with no evidence in this repository** — no vendored module reads them.
    Kept because an unused enum value costs nothing while adding one later costs a `version:`
    bump for every archived `pipeline.yml`, and `MD0108` refuses a contract naming a key its
    module does not read, so a wrong inclusion fails loudly at build rather than silently at run.

    **`when` is deliberately absent.** It is a boolean that skips a process entirely, so a
    setting could switch off a step while `steps:` and `inputs:` still describe it running —
    a second routing mechanism competing with resolution. Whether a step exists is decided by
    resolving the goal, not by a setting.
    """

    ARGS = "args"
    ARGS2 = "args2"
    ARGS3 = "args3"
    PREFIX = "prefix"


TEMPLATED: frozenset[ExtKey] = frozenset({ExtKey.ARGS, ExtKey.ARGS2, ExtKey.ARGS3})
"""The keys whose value composes into an argument string, and so take a `template`.

`prefix` names output files and takes one typed value; a directive likewise. `cpus =
"--cpus 12"` is not a thing, which is why a template on those routes is refused rather than
ignored.
"""


class Join(StrEnum):
    """How two channels filling one process input are matched.

    Closed for the same reason `Via` is: each member needs its own line in the emitter.

    There is no default because broadcast and per-sample pairing have different cardinality.
    `.combine()` is a Cartesian product, while `.join()` pairs matching sample metadata.
    """

    BROADCAST = "broadcast"
    """`.combine()` — the later ports are one thing every sample is paired against."""
    BY_SAMPLE = "by_sample"
    """`.join()` — the later ports are per-sample and match on the meta map."""
    BY_KEY = "by_key"
    """`.join()` on a key each sample's row carries (`NfInput.key`, #466): a patient's tumour and
    normal. Exactly one member per port and key, or the run stops naming the key."""
    BY_REF = "by_ref"
    """The later port takes the item of the sample the first one's `sample_ref` names
    (`NfInput.key`, #466): a ChIP sample and its control, read once for every sample naming it."""


class Route:
    """What a route can carry, and how (audit 4, X15). One class per `Via`, in `ROUTES`; code
    elsewhere asks `route(via)` rather than comparing `via` to a member."""

    via: ClassVar[Via]
    omittable: ClassVar[bool] = False
    """An unanswered setting is optional here, and the tool's default applies."""
    keyed: ClassVar[bool] = False
    """A setting names a key within the route (`ext.args`); required here, forbidden elsewhere."""
    carried_in_meta: ClassVar[bool] = False
    """The value rides into the module on its first input's `meta` map."""
    dropped_per_task: ClassVar[bool] = False
    """A setting a sample's facts forbid may be left unset for that sample alone: its fragment is
    written per task, and an unset value writes none."""

    def decided_at_run(self, template: str | None) -> bool:
        """Whether a value can be written per task from its sample's `meta`."""
        return False

    def written_raw(self, template: str | None) -> bool:
        """Whether the value lands in the config as text, unquoted (MD0221 guards it)."""
        return False

    def one_writer(self, key: ExtKey | None) -> bool:
        """Whether the destination takes one setting's value, so two writing it collide."""
        return False

    def refusal(self, name: str, key: ExtKey | None, template: str | None) -> str | None:
        """Why a setting declared this way cannot carry a value, coded; None when it can."""
        if self.keyed and key is None:
            return coded("MD0205", f"{name} declares via: {self.via} without a key")
        if not self.keyed and key is not None:
            return coded("MD0205", f"{name} declares key: {key} on via: {self.via}, which has "
                         "no keyspace")
        return self._template_refusal(name, key, template)

    def _template_refusal(self, name: str, key: ExtKey | None, template: str | None
                          ) -> str | None:
        if template is not None:
            return coded("MD0204", f"{name} routes to {self.via}, which takes one typed value "
                         "rather than an argument string, so a template has nothing to compose "
                         "into")
        return None


class ExtRoute(Route):
    via = Via.EXT
    omittable = True
    keyed = True
    dropped_per_task = True

    def decided_at_run(self, template):
        return True

    def written_raw(self, template):
        return template is None

    def one_writer(self, key):
        return key not in TEMPLATED

    def _template_refusal(self, name, key, template):
        if key in TEMPLATED and (template is None or "{value}" not in template):
            return coded("MD0204", f"{name} routes to ext.{key} but its template does not "
                         "mention {value}, so the resolved value would be discarded while real "
                         "flags were emitted")
        if key in TEMPLATED:
            return None
        return super()._template_refusal(name, key, template)


class MetaRoute(Route):
    via = Via.META
    carried_in_meta = True


class DirectiveRoute(Route):
    via = Via.DIRECTIVE
    omittable = True

    def decided_at_run(self, template):
        """Only a sized directive: its unit says what the run's number counts (#509)."""
        return template is not None

    def refusal(self, name, key, template):
        if key is None and name not in LEGAL_DIRECTIVES:
            return coded("MD0209", f"{name} is not a process directive Nextflow "
                         f"{NEXTFLOW_VERSION} accepts. An unknown directive inside a `withName` "
                         "block is silently ignored, so this would be a setting that does "
                         "nothing.")
        return super().refusal(name, key, template)

    def _template_refusal(self, name, key, template):
        units = UNIT_TEMPLATES.get(name)
        if template is not None and (units is None or template not in units):
            allowed = ", ".join(sorted(units)) if units else "none"
            return coded("MD0204", f"{name} routes to directive with template {template!r}; a "
                         f"directive takes one typed value, and the only templates {name} takes "
                         f"are: {allowed}")
        return None


class PositionalRoute(Route):
    via = Via.POSITIONAL


ROUTES: Mapping[Via, Route] = {r.via: r for r in (ExtRoute(), MetaRoute(), DirectiveRoute(),
                                                  PositionalRoute())}
"""Every route, by `Via`."""


def route(via: Via) -> Route:
    return ROUTES[via]


OMITTABLE: frozenset[Via] = frozenset(v for v, r in ROUTES.items() if r.omittable)
"""Routes on which an unanswered setting is optional and the tool default applies.

`POSITIONAL` is not here because an empty call slot reads `null` and Nextflow fails at launch.
Nor is `META`, although the emitter omits it too: a module reading `meta.<name>` gets `null`, and
what it does then is the module's business, not a default anyone documented.
"""
