"""Canonical settings catalogue grouped into Mendel- and Wiener-served sections."""

from comeni_core.runtime import Runtime
from comeni_core.settings.declare import FROM_ENV, EnvItem, Setting, Where
from comeni_core.settings.providers import PROVIDERS
from comeni_core.settings.reasons import Designed, ReadOnlyHere
from comeni_core.settings.retention import CHOICES, WHEN_IT_ENDS
from comeni_core.settings.sections import Catalogue, Section

THEME = Setting.choice(
    key="appearance.theme",
    label="Theme",
    help=(
        "Light or dark. Kept by this browser, so another browser or another person keeps "
        "their own. Match the system follows your operating system's setting."
    ),
    options=[("system", "Match the system"), ("light", "Light"), ("dark", "Dark")],
    default="system",
    where=Where.BROWSER,
)

APPEARANCE = Section(
    key="appearance",
    title="Appearance",
    lede="How Comeni looks in this browser.",
    order=1,
    settings=(THEME,),
)

PACING = Setting.choice(
    key="building.pacing",
    label="Pacing",
    help=(
        "How the build walks you through its steps: together, step by step, or set up at once "
        "and stopping only where it needs you. Ask me every time asks at the start of each build."
    ),
    options=[
        ("together", "Go through it together"),
        ("stop_where_needed", "Set it up, stop only where you need me"),
        ("ask", "Ask me every time"),
    ],
    default="ask",
    env="COMENI_BUILD_PACING",
)

EXPLAIN = Setting.choice(
    key="building.explain",
    label="Explain each question",
    help=(
        "Under each question about your data: what it is, where it usually comes from, and why "
        "this analysis needs it. Kept by this browser. Each explanation can still be opened or "
        "folded on its own."
    ),
    options=[("open", "Open"), ("collapsed", "Collapsed")],
    default="open",
    where=Where.BROWSER,
)

TIER4_ANSWERS = Setting.choice(
    key="building.tier4",
    label="Choices no rule settles",
    help=(
        "What happens at a tier-4 choice, where no rule decides. In the consultant build it "
        "always stops for you; letting a model propose the answer, always flagged as a model's, "
        "is designed."
    ),
    options=[("stop", "Always stop for me"), ("model", "Let a model answer, flagged")],
    default="stop",
    env="COMENI_BUILD_TIER4",
    unavailable=Designed(where="letting a model answer comes after the consultant build"),
)

BUILDING = Section(
    key="building",
    title="Building",
    lede="How the build walks you through a pipeline, and how much it explains on the way.",
    order=2,
    settings=(PACING, EXPLAIN, TIER4_ANSWERS),
)

PURPOSE_NAMES = ("want", "talk", "tier4", "readback", "forge")
"""Model purposes whose environment pin is `COMENI_AI_MODEL_<NAME>`."""


CONNECTIONS = Setting.collection(
    key="models.connections",
    label="Connections",
    help=(
        "Where models are reached: a model server on this machine or your network, or a "
        "provider with a key. Add one, test it, then choose a model for each purpose below."
    ),
    fields=(
        Setting.choice(
            key="connection.provider", label="Provider",
            help="The provider used for setup, model discovery, and authentication.",
            options=[(p.id, p.label) for p in PROVIDERS],
            default="custom",
        ),
        Setting.text(
            key="connection.name",
            label="Name",
            help="What this connection is called here, e.g. Local Ollama.",
        ),
        Setting.choice(
            key="connection.server",
            label="Server",
            help="What answers at the endpoint. It decides how model ids are written.",
            options=[
                ("ollama", "Ollama"),
                ("openai_compatible", "Another OpenAI-compatible server (vLLM, LM Studio)"),
                ("hosted", "A hosted provider"),
            ],
            default="ollama",
        ),
        Setting.text(
            key="connection.endpoint",
            label="Endpoint",
            help="The server's address, e.g. http://ollama:11434. Empty for a hosted provider.",
        ),
        Setting.secret(
            key="connection.key",
            label="Key",
            help="The provider's API key. Stored sealed; shown only as its last four characters.",
        ),
    ),
    from_env=EnvItem(
        name=FROM_ENV,
        # Any environment-selected model needs the shared endpoint and key record.
        present_when=(
            "COMENI_AI_MODEL",
            *(f"COMENI_AI_MODEL_{name.upper()}" for name in PURPOSE_NAMES),
        ),
        fields={"endpoint": "COMENI_AI_BASE_URL", "key": "COMENI_AI_API_KEY"},
    ),
    actions=("test", "models"),
)


def _purpose(name: str, label: str, help: str) -> Setting:
    return Setting.model(
        key=f"models.{name}",
        label=label,
        help=help,
        of="models.connections",
        env=f"COMENI_AI_MODEL_{name.upper()}",
    )


DEFAULT_MODEL = Setting.model(
    key="models.default",
    label="Default model",
    help=(
        "The model every purpose uses unless it names its own. Choose it here; an install set up "
        "with COMENI_AI_MODEL shows that model through its own connection."
    ),
    of="models.connections",
    env="COMENI_AI_MODEL",
)
MODEL_WANT = _purpose(
    "want",
    "Understanding what you want",
    "Reads what you asked for and picks what it should produce. The call most worth a strong "
    "model.",
)
MODEL_TALK = _purpose(
    "talk",
    "Talking with you",
    "Phrases the questions the build asks you and reads your replies. A small model is enough.",
)
MODEL_TIER4 = _purpose(
    "tier4",
    "Choosing where the rules cannot",
    "Proposes an answer to a choice no rule settles (tier 4). Always shown to you as a model's.",
)
MODEL_READBACK = _purpose(
    "readback",
    "Reading the plan back",
    "Says back, in a sentence, what the pipeline will do, so you can check it was understood.",
)
MODEL_FORGE = _purpose(
    "forge",
    "Adapting tools",
    "Drafts a new tool's contract in the registry's workshop, for a person to review.",
)
MODEL_FORGE_REVIEW = _purpose(
    "forge_review", "Reviewing tool drafts",
    "Comments on each drafted item for you to check. Off unless a model is chosen here.",
).model_copy(update={"inherit_default": False})
PURPOSE_SETTINGS = (MODEL_WANT, MODEL_TALK, MODEL_TIER4, MODEL_READBACK, MODEL_FORGE,
                    MODEL_FORGE_REVIEW)

WHERE_PURPOSES = Setting.readonly(
    key="privacy.where",
    label="Where each purpose goes",
    help=(
        "For each purpose, whether what it sends stays on this machine or your network, or "
        "goes to a provider. Worked out from the connection each purpose uses."
    ),
    unavailable=ReadOnlyHere(why="worked out from Settings → Models"),
)

MODELS = Section(
    key="models",
    title="Models",
    lede="Where models are reached, and which one answers each part of the conversation.",
    order=3,
    settings=(CONNECTIONS, DEFAULT_MODEL, *PURPOSE_SETTINGS),
)

RO = ReadOnlyHere(why="reported by the server; not changed here")

def _reported(key: str, label: str, help: str, why: ReadOnlyHere = RO) -> Setting:
    return Setting.readonly(key=key, label=label, help=help, unavailable=why)


REGISTRY_ROOT = _reported(
    "registry.root",
    "Registry",
    "The folder the tools and types are read from, set when Comeni was installed.",
)
REGISTRY_LAYERS = _reported(
    "registry.layers",
    "Layers",
    "Each layer stacked on the registry, in order. A later layer can replace an earlier "
    "one's tool.",
)
REGISTRY_RELEASE = Setting.text(
    key="registry.release",
    label="Registry release",
    help=(
        "Which release of the registry to build with: latest, or a version such as v0.5.0 to stay "
        "on it. A pinned installation never moves; latest moves when a newer release loads."
    ),
    env="MENDEL_REGISTRY_RELEASE",
    default="latest",
)
RELEASE_IN_USE = _reported(
    "registry.release_in_use",
    "Release in use",
    "What this installation is built with now, and why, if it is not what was asked for.",
)
GITHUB_TOKEN = _reported(
    "registry.github",
    "GitHub token",
    "Lets the forge open pull requests and publish releases on the registry. Set or not.",
    ReadOnlyHere(why="the forge needs a source install, where it is COMENI_FORGE_GITHUB_TOKEN"),
)
VERSIONS = _reported(
    "system.versions", "Versions", "The version of each part of this installation."
)
DATABASE = _reported("system.database", "Database", "Whether Mendel's database answers.")
REDIS = _reported("system.redis", "Job queue", "Whether the queue that runs model jobs answers.")
MODEL_SERVER = _reported(
    "system.model",
    "Default model's server",
    "Whether anything answers at the default model's endpoint. A hosted provider is not probed.",
)

PRIVACY = Section(
    key="privacy",
    title="Privacy & data",
    lede="Where each purpose's data goes.",
    order=4,
    settings=(WHERE_PURPOSES,),
)
def _limit(key: str, label: str, help: str, default: str, env: str,
           *, when_it_ends: bool = False) -> Setting:
    """Declare a retention choice, optionally including deletion when a run ends."""
    options = [CHOICES[0], WHEN_IT_ENDS, *CHOICES[1:]] if when_it_ends else CHOICES
    return Setting.choice(key=key, label=label, help=help, options=options, default=default,
                          env=env)


MODEL_REPLIES = _limit(
    "retention.model_replies_days", "Model replies",
    "The text a model sent back, including anything it quoted from a sample it read, is "
    "cleared after this long. The record that the call happened, and every decision, stay.",
    "30", "COMENI_RETENTION_MODEL_REPLIES_DAYS",
)
DRAFTS = _limit(
    "retention.drafts_days", "Drafts and conversations",
    "A pipeline nobody has changed for this long is deleted, with its conversation, its "
    "decisions and its gate results. Its runs stay: they are kept under Data retention: runs.",
    "keep", "COMENI_RETENTION_DRAFTS_DAYS",
)
RETENTION = Section(
    key="retention",
    title="Data retention",
    lede="How long this installation keeps what it stores while you build. Anything not listed "
         "is kept until you delete it.",
    order=5,
    settings=(MODEL_REPLIES, DRAFTS),
)

WORK_SUCCEEDED = _limit(
    "retention_runs.work_succeeded_days", "Working files of a run that succeeded",
    "Nextflow's intermediate files, which hold data from your samples, are deleted after this "
    "long. The results and the run's record stay.",
    "0", "WIENER_RETENTION_WORK_SUCCEEDED_DAYS", when_it_ends=True,
)
WORK_FAILED = _limit(
    "retention_runs.work_failed_days", "Working files of a run that failed or was stopped",
    "Kept a while so a failure can be looked into, then deleted. The results and the run's "
    "record stay.",
    "7", "WIENER_RETENTION_WORK_FAILED_DAYS", when_it_ends=True,
)
RUNS = _limit(
    "retention_runs.runs_days", "Runs and results",
    "A finished run is deleted whole after this long: its record, its results and its files.",
    "keep", "WIENER_RETENTION_RUNS_DAYS",
)
RETENTION_RUNS = Section(
    key="retention_runs",
    title="Data retention: runs",
    lede="How long Wiener keeps what a run leaves behind.",
    order=6,
    served_by="wiener",
    settings=(WORK_SUCCEEDED, WORK_FAILED, RUNS),
)


REFERENCE_DOWNLOADS = Setting.toggle(
    key="registry.reference_downloads",
    label="Download standard references",
    help=(
        "Lets References download a standard genome and its annotation, such as human GRCh38 "
        "from Ensembl, once for every analysis on this machine. Each file comes from the address "
        "the registry pins and is used only if its checksum matches. Nothing about your data is "
        "sent. Off, Comeni makes no such request."
    ),
    default=False,
    env="COMENI_REFERENCE_DOWNLOADS",
)
REGISTRY = Section(
    key="registry",
    title="Registry & sources",
    lede="Where tools and types are read from, and what the forge can reach.",
    order=8,
    settings=(REGISTRY_RELEASE, RELEASE_IN_USE, REGISTRY_ROOT, REGISTRY_LAYERS, GITHUB_TOKEN,
              REFERENCE_DOWNLOADS),
)
FORGE_COOLDOWN = Setting.number(
    key="forge.cooldown_days",
    label="Wait before proposing an update",
    help=(
        "Days an upstream change must settle before the forge proposes it, so a burst of nf-core "
        "commits becomes one proposal. Only while the forge is switched on (COMENI_FORGE=on)."
    ),
    default=3, minimum=0, maximum=60, env="COMENI_FORGE_COOLDOWN_DAYS",
)
FORGE_LIMIT = Setting.number(
    key="forge.limit",
    label="Proposals at once",
    help=(
        "How many proposals may be open at a time. The forge drafts and tests each one, which "
        "spends model calls and runs tests on this machine; it opens no more than this."
    ),
    default=3, minimum=1, maximum=20, env="COMENI_FORGE_LIMIT",
)
FORGE_IGNORED = Setting.text(
    key="forge.ignored",
    label="Never propose updates for",
    help="Tools the forge leaves alone, by name, separated by commas: samtools, fastp.",
    env="COMENI_FORGE_IGNORED",
)
FORGE_PINNED = Setting.text(
    key="forge.pinned",
    label="Hold where they are",
    help=(
        "Tools kept at the version the registry has, by name, separated by commas. The forge "
        "proposes nothing for them until they are taken off this list."
    ),
    env="COMENI_FORGE_PINNED",
)
FORGE = Section(
    key="forge",
    title="Forge",
    lede="How the forge proposes updates when upstream changes. Off unless COMENI_FORGE=on.",
    order=10,
    settings=(FORGE_COOLDOWN, FORGE_LIMIT, FORGE_IGNORED, FORGE_PINNED),
)

AUTHOR = Setting.text(
    key="system.author",
    label="Your name",
    help=(
        "Written beside what is done here: a pipeline started, an answer given, a tool "
        "approved. Attribution, not an account: everyone using this installation is recorded "
        "under it. Empty uses the name git knows, if it knows one."
    ),
    env="COMENI_AUTHOR",
)

SYSTEM = Section(
    key="system",
    title="System",
    lede="Who is recorded as working here, what is installed, and whether each part answers.",
    order=9,
    settings=(AUTHOR, VERSIONS, DATABASE, REDIS, MODEL_SERVER),
)

WIENER_ENV = ReadOnlyHere(why="set when Comeni was installed")

CONTAINER_RUNTIME = _reported(
    "running.runtime",
    "Container runtime",
    "What runs each step's container here: " + ", ".join(r.value for r in Runtime)
    + ". WIENER_CONTAINER_PROFILE.",
    WIENER_ENV,
)
LOST_AFTER = Setting.choice(
    key="running.lost_after",
    label="Call a run lost after",
    help=(
        "How long a run may say nothing before it is called lost. Choose longer than your "
        "slowest step: a run called lost that speaks again goes back to running."
    ),
    options=[("30", "30 minutes"), ("60", "1 hour"), ("120", "2 hours"), ("360", "6 hours"),
             ("720", "12 hours"), ("1440", "24 hours")],
    default="30",
    env="WIENER_LOST_AFTER_MINUTES",
)
API_TOKEN = _reported(
    "running.token",
    "Who may submit runs",
    "Whether Wiener asks for a token. Open is fine on a laptop; anything reachable needs one.",
    WIENER_ENV,
)
TELEMETRY = _reported(
    "running.telemetry",
    "Telemetry",
    "Whether run traces and metrics are sent anywhere. Off unless WIENER_OTLP_ENDPOINT is set; "
    "a privacy matter, kept here because Wiener is what sends them.",
    WIENER_ENV,
)
RUNNERS = Setting.collection(
    key="running.runners",
    label="Places to run",
    help=(
        "Somewhere besides this machine that runs a pipeline's steps: AWS Batch, Azure "
        "Batch, or a cluster or server over SSH. "
        "Nextflow still runs here and the results come back here; each step runs there, and "
        "the files a run uses are copied to the bucket for that run, then deleted with it. "
        "The secret is stored sealed. Use a key limited to one bucket and one queue."
    ),
    fields=(
        Setting.text(key="runner.name", label="Name",
                     help="How a run sheet names it: lowercase letters, digits and dashes."),
        Setting.text(key="runner.label", label="Label",
                     help="What a run sheet shows, e.g. AWS Batch."),
        Setting.text(key="runner.kind", label="Kind",
                     help="Which service runs the steps; Wiener lists the kinds it can run on."),
        Setting.text(key="runner.region", label="Region", help="The region, e.g. eu-west-1."),
        Setting.text(key="runner.queue", label="Job queue",
                     help="The Batch job queue's name or ARN, ENABLED and VALID; or the "
                          "scheduler's partition or queue, if any."),
        Setting.text(key="runner.bucket", label="Bucket",
                     help="The S3 bucket a run's inputs and work are copied to."),
        Setting.text(key="runner.prefix", label="Prefix",
                     help="The folder in the bucket or container Comeni may use, e.g. comeni."),
        Setting.text(key="runner.cli_path", label="AWS CLI path",
                     help="Where the AWS CLI is on the queue's instances, e.g. "
                          "/home/ec2-user/miniconda/bin/aws."),
        Setting.text(key="runner.access_key_id", label="Access key id",
                     help="An IAM user's access key id, limited to the bucket prefix and "
                          "the queue."),
        Setting.secret(key="runner.secret_access_key", label="Secret access key",
                       help="Stored sealed; shown only as its last four characters."),
        Setting.text(key="runner.location", label="Location",
                     help="The Batch account's region, e.g. westeurope."),
        Setting.text(key="runner.batch_account", label="Batch account",
                     help="The Batch account's name."),
        Setting.secret(key="runner.batch_account_key", label="Batch account key",
                       help="Stored sealed; shown only as its last four characters."),
        Setting.text(key="runner.storage_account", label="Storage account",
                     help="The storage account a run's inputs and work are copied to."),
        Setting.secret(key="runner.storage_account_key", label="Storage account key",
                       help="Stored sealed; shown only as its last four characters."),
        Setting.text(key="runner.container", label="Container",
                     help="The blob container in that storage account."),
        Setting.text(key="runner.host", label="Host",
                     help="The cluster's login node or the server, e.g. "
                          "login.hpc.example.org."),
        Setting.number(key="runner.port", label="Port",
                       help="The port sshd listens on; usually 22.", default=22,
                       minimum=1, maximum=65535),
        Setting.text(key="runner.user", label="User", help="Your account on the host."),
        Setting.text(key="runner.host_key", label="Host key",
                     help="The host's line from known_hosts, e.g. from ssh-keyscan; no host "
                          "is trusted on first use."),
        Setting.secret(key="runner.private_key", label="Private key",
                       help="Stored sealed; it never touches the disk, even during a run."),
        Setting.text(key="runner.remote_root", label="Folder on the host",
                     help="Where runs are kept there, e.g. /scratch/you/comeni."),
        Setting.choice(key="runner.scheduler", label="Scheduler",
                       help="What runs each step there.",
                       options=[("slurm", "Slurm"), ("pbspro", "PBS Pro"), ("lsf", "LSF"),
                                ("sge", "Grid Engine"), ("local", "No scheduler")],
                       default="slurm"),
        Setting.choice(key="runner.runtime", label="Container runtime",
                       help="What runs each step's container there. Clusters usually have "
                            "Apptainer or Singularity.",
                       options=[("", "Same as this machine"),
                                *((r.value, r.label) for r in Runtime)],
                       default=""),
        Setting.text(key="runner.shared_here", label="Shared folder here",
                     help="A folder on this machine the cluster also sees, e.g. /mnt/lab. "
                          "Files under it are read in place, never copied."),
        Setting.text(key="runner.shared_there", label="Same folder on the cluster",
                     help="That folder as the cluster sees it, e.g. /shared/lab."),
    ),
)
SOURCES = Setting.collection(
    key="running.sources",
    label="Cloud data",
    help=(
        "A bucket or container your data already sits in, read in place: Data lists its folders "
        "and measures each file's first 4 MB, and a run reads the files where they are. Comeni "
        "only reads it. Use a key that can read that bucket or container and nothing else."
    ),
    fields=(
        Setting.text(key="source.name", label="Name",
                     help="How Data names it: lowercase letters, digits and dashes."),
        Setting.text(key="source.label", label="Label", help="What Data shows, e.g. Lab bucket."),
        Setting.text(key="source.kind", label="Kind",
                     help="Which storage the data is in; Wiener lists the kinds it can read."),
        Setting.text(key="source.region", label="Region", help="S3: the bucket's region."),
        Setting.text(key="source.bucket", label="Bucket", help="S3: the bucket's name."),
        Setting.text(key="source.access_key_id", label="Access key id",
                     help="S3: a key that can list and read the bucket, and nothing else."),
        Setting.secret(key="source.secret_access_key", label="Secret access key",
                       help="S3: stored sealed; shown only as its last four characters."),
        Setting.text(key="source.storage_account", label="Storage account",
                     help="The storage account's name."),
        Setting.secret(key="source.storage_account_key", label="Storage account key",
                       help="Stored sealed; shown only as its last four characters."),
        Setting.text(key="source.container", label="Container",
                     help="The blob container the data is in."),
        Setting.text(key="source.prefix", label="Folder",
                     help="Only this folder of the bucket or container is offered; empty for all."),
    ),
)
RUNNING = Section(
    key="running",
    title="Running",
    lede="How runs execute: where, and when a quiet run is called lost.",
    order=7,
    served_by="wiener",
    settings=(RUNNERS, SOURCES, CONTAINER_RUNTIME, LOST_AFTER, API_TOKEN, TELEMETRY),
)

DEV_MODE = Setting.toggle(
    key="dev.mode",
    label="Dev mode",
    help=(
        "Add registry detail to the build: each gap's kind and the file that would fix it, and "
        "a stop at every step with a gap. Off, the build still says what the registry lacks "
        "and still stops wherever it needs you."
    ),
    default=False,
    env="COMENI_DEV_MODE",
)
DEVELOPER = Section(
    key="dev",
    title="Developer",
    lede="For the people fixing the registry: what the build would otherwise route around.",
    order=99,
    settings=(DEV_MODE,),
)

CATALOGUE = Catalogue(
    sections=(APPEARANCE, BUILDING, MODELS, PRIVACY, RETENTION, RETENTION_RUNS, RUNNING, REGISTRY,
              FORGE, SYSTEM, DEVELOPER)
)
