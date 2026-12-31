"""Canonical settings catalogue grouped into Mendel- and Wiener-served sections."""

from comeni_core.runtime import Runtime
from comeni_core.settings.declare import FROM_ENV, Control, EnvItem, Setting, Where
from comeni_core.settings.providers import PROVIDERS
from comeni_core.settings.reasons import Designed, ReadOnlyHere
from comeni_core.settings.retention import AXIS, ONLY_FOR_RUNS, WHEN_IT_ENDS
from comeni_core.settings.sections import Catalogue, Page, Section

THEME = Setting.choice(
    key="appearance.theme",
    control=Control.PREVIEWS,
    label="Theme",
    description="Light, dark, or the same as your computer. This browser only.",
    consequence="only this browser changes; another browser or another person keeps their own.",
    options=[("system", "Match the system"), ("light", "Light"), ("dark", "Dark")],
    default="system",
    where=Where.BROWSER,
)

APPEARANCE = Section(
    page="appearance",
    key="appearance",
    title="Appearance",
    lede="How Comeni looks in this browser.",
    order=1,
    settings=(THEME,),
)

PACING = Setting.choice(
    key="building.pacing",
    control=Control.CARDS,
    label="Pacing",
    description="How often the assistant stops to ask you something while it builds.",
    consequence=(
        "this changes how often you are asked, not what gets built. Every choice is still "
        "recorded, and you can review it later."
    ),
    options=[
        ("together", "Step by step"),
        ("stop_where_needed", "Only when needed"),
        ("ask", "Ask each time"),
    ],
    described={
        "together": "The assistant checks with you at every step.",
        "stop_where_needed": "It sets things up and only asks what it can't work out.",
        "ask": "You choose at the start of every build.",
    },
    default="ask",
    env="COMENI_BUILD_PACING",
)

EXPLAIN = Setting.choice(
    key="building.explain",
    label="Explain each question",
    description=(
        "A short explanation under each question about your data: what it means and why it is "
        "needed. This browser only."
    ),
    consequence="each explanation can still be opened or folded on its own.",
    options=[("open", "Open"), ("collapsed", "Collapsed")],
    default="open",
    where=Where.BROWSER,
)

TIER4_ANSWERS = Setting.choice(
    key="building.tier4",
    label="Choices no rule decides",
    description=(
        "For now Comeni always asks you. Letting the AI suggest an answer, clearly marked as its "
        "suggestion, is planned."
    ),
    consequence="nothing yet: this setting cannot be changed until the AI may suggest answers.",
    options=[("stop", "Always ask me"), ("model", "Let the AI suggest, marked")],
    default="stop",
    env="COMENI_BUILD_TIER4",
    unavailable=Designed(where="letting the AI suggest answers comes later"),
)

BUILDING = Section(
    page="building",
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
    control=Control.CONNECTIONS,
    label="Connections",
    description=(
        "How Comeni reaches an AI model: one on this computer (like Ollama), a company's API "
        "with your key, or your ChatGPT subscription."
    ),
    consequence="anything using a removed connection stops working until you pick another model.",
    fields=(
        Setting.choice(
            key="connection.provider", label="Provider",
            description="The provider used for setup, model discovery, and authentication.",
            options=[(p.id, p.label) for p in PROVIDERS],
            default="custom",
        ),
        Setting.text(
            key="connection.name",
            label="Name",
            description="What this connection is called here, e.g. Local Ollama.",
        ),
        Setting.choice(
            key="connection.server",
            label="Server",
            description="What answers at the endpoint. It decides how model ids are written.",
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
            description=(
                "The server's address, e.g. http://ollama:11434. Empty for a hosted provider."
            ),
        ),
        Setting.secret(
            key="connection.key",
            label="Key",
            description=(
                "The provider's API key. Stored sealed; shown only as its last four characters."
            ),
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


TASKS = "Pick a model per task"
"""The disclosure the per-task models open under (#698)."""


def _purpose(name: str, label: str, description: str, consequence: str) -> Setting:
    return Setting.model(
        key=f"models.{name}",
        group=TASKS,
        label=label,
        description=description,
        consequence=consequence,
        of="models.connections",
        env=f"COMENI_AI_MODEL_{name.upper()}",
    )


DEFAULT_MODEL = Setting.model(
    key="models.default",
    label="Default model",
    description="The model Comeni uses for every task, unless you pick another one for that task.",
    consequence=(
        "your text is sent to wherever the model runs. A model on this computer keeps it here; "
        "an online service such as OpenAI receives it."
    ),
    of="models.connections",
    env="COMENI_AI_MODEL",
)
SENT = "what this task sends goes to wherever the model you pick runs."
MODEL_WANT = _purpose(
    "want",
    "Understanding your request",
    "Works out what you are asking for. The task most worth a strong model.",
    SENT,
)
MODEL_TALK = _purpose(
    "talk",
    "Asking you questions",
    "Writes the questions the assistant asks and reads your answers. A small model is enough.",
    SENT,
)
MODEL_TIER4 = _purpose(
    "tier4",
    "Suggesting answers",
    "Suggests an answer when no rule decides, always marked for you to check.",
    SENT,
)
MODEL_READBACK = _purpose(
    "readback",
    "Summarising the pipeline",
    "Describes in one sentence what the pipeline will do, so you can check it was understood.",
    SENT,
)
MODEL_FORGE = _purpose(
    "forge",
    "Adding new tools",
    "Drafts the description of a new tool for someone to review.",
    SENT,
)
MODEL_FORGE_REVIEW = _purpose(
    "forge_review", "Reviewing new tools",
    "Comments on each drafted tool for you to check. Off until you pick a model for it.",
    "picking a model turns it on; what it reads goes to wherever that model runs.",
).model_copy(update={"inherit_default": False})
PURPOSE_SETTINGS = (MODEL_WANT, MODEL_TALK, MODEL_TIER4, MODEL_READBACK, MODEL_FORGE,
                    MODEL_FORGE_REVIEW)


MODELS = Section(
    page="models",
    key="models",
    title="Models",
    lede="The AI models Comeni uses, and where your text is sent.",
    order=3,
    settings=(CONNECTIONS, DEFAULT_MODEL, *PURPOSE_SETTINGS),
)

RO = ReadOnlyHere(why="reported by the server; not changed here")

DETAILS = "Technical details"
"""Where the rows only a person fixing an install needs open (#701)."""


def _reported(key: str, label: str, description: str, why: ReadOnlyHere = RO,
              group: str | None = DETAILS) -> Setting:
    return Setting.readonly(key=key, label=label, description=description, unavailable=why,
                            group=group)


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
    control=Control.RELEASE,
    label="Registry version",
    description=(
        "The version of the registry, the library of tools new pipelines are built from: latest, "
        "or one such as v0.5.0."
    ),
    consequence=(
        "if you stop updating, new pipelines are built the same way until you update again. "
        "Pipelines you already built keep the version they were made with."
    ),
    env="MENDEL_REGISTRY_RELEASE",
    default="latest",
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
DATABASE = _reported("system.database", "Database", "Whether the database answers.")
REDIS = _reported("system.redis", "Task queue", "Whether the queue that runs AI tasks answers.")
MODEL_SERVER = _reported(
    "system.model",
    "Default model's server",
    "Whether anything answers at the default model's endpoint. A hosted provider is not probed.",
)

def _limit(key: str, label: str, description: str, consequence: str, default: str, env: str,
           *, when_it_ends: bool = False) -> Setting:
    """Declare a retention limit on the shared time axis; *End of run* is offered only to what a
    run leaves behind (#700)."""
    return Setting.choice(key=key, label=label, description=description, consequence=consequence,
                          options=[(value, name) for value, name, _ in AXIS],
                          described={value: said for value, _, said in AXIS},
                          designed={} if when_it_ends else {WHEN_IT_ENDS: ONLY_FOR_RUNS},
                          default=default, env=env, control=Control.TIMELINE)


MODEL_REPLIES = _limit(
    "retention.model_replies_days", "AI responses",
    "The text an AI model sent back. It can include parts of sample files it read.",
    "responses are deleted after this time. Your decisions and the log of each request are kept, "
    "so you can still see how a pipeline was built.",
    "30", "COMENI_RETENTION_MODEL_REPLIES_DAYS",
)
DRAFTS = _limit(
    "retention.drafts_days", "Unfinished pipelines",
    "Pipelines you started, with their chat history and the checks they ran.",
    "a pipeline nobody has opened for this long is deleted with its chat. Its runs are kept.",
    "keep", "COMENI_RETENTION_DRAFTS_DAYS",
)
RETENTION = Section(
    page="data",
    key="retention",
    title="While you build",
    lede="AI responses and unfinished pipelines.",
    order=5,
    settings=(MODEL_REPLIES, DRAFTS),
)

WORK_SUCCEEDED = _limit(
    "retention_runs.work_succeeded_days", "Temporary files, successful runs",
    "Files Nextflow writes while a run is in progress. They hold data from your samples and can "
    "be very large.",
    "deleting them frees disk space. Your results are kept, but you can't resume the run "
    "partway through.",
    "0", "WIENER_RETENTION_WORK_SUCCEEDED_DAYS", when_it_ends=True,
)
WORK_FAILED = _limit(
    "retention_runs.work_failed_days", "Temporary files, failed or stopped runs",
    "The same temporary files, from a run that failed or that you stopped.",
    "keeping them lets you find out what went wrong or resume the run. Once they are deleted, "
    "a resumed run starts again from the beginning.",
    "7", "WIENER_RETENTION_WORK_FAILED_DAYS", when_it_ends=True,
)
RUNS = _limit(
    "retention_runs.runs_days", "Finished runs and results",
    "Everything about a finished run: its history, results and files.",
    "the whole run is deleted, results included. Only set a limit if you need the disk space "
    "more than the history.",
    "keep", "WIENER_RETENTION_RUNS_DAYS",
)
RETENTION_RUNS = Section(
    page="data",
    key="retention_runs",
    title="Runs",
    lede="What a run leaves behind.",
    order=6,
    served_by="wiener",
    settings=(WORK_SUCCEEDED, WORK_FAILED, RUNS),
)


REFERENCE_DOWNLOADS = Setting.toggle(
    key="registry.reference_downloads",
    label="Download standard references",
    description=(
        "Let Comeni download common reference genomes, such as human GRCh38 from Ensembl. Each "
        "is downloaded once and shared by all your analyses."
    ),
    consequence=(
        "on, each file comes from the address the tool library names and is used only if its "
        "checksum matches; nothing about your data is sent. Off, Comeni makes no such request."
    ),
    default=False,
    env="COMENI_REFERENCE_DOWNLOADS",
)
REGISTRY = Section(
    page="registry",
    key="registry",
    title="Version and downloads",
    lede="Which tools new pipelines are built from, and what Comeni may download.",
    order=8,
    settings=(REGISTRY_RELEASE, REGISTRY_ROOT, REGISTRY_LAYERS, GITHUB_TOKEN,
              REFERENCE_DOWNLOADS),
)
FORGE_COOLDOWN = Setting.number(
    key="forge.cooldown_days",
    label="Wait before proposing an update",
    description="Days an upstream change must settle before the forge proposes it.",
    consequence=(
        "a burst of upstream changes becomes one proposal; a longer wait means fewer, later "
        "proposals."
    ),
    default=3, minimum=0, maximum=60, env="COMENI_FORGE_COOLDOWN_DAYS",
)
FORGE_LIMIT = Setting.number(
    key="forge.limit",
    label="Proposals at once",
    description="How many update proposals may be open at a time.",
    consequence=(
        "each proposal is drafted and tested, which uses AI calls and runs tests on this "
        "computer."
    ),
    default=3, minimum=1, maximum=20, env="COMENI_FORGE_LIMIT",
)
FORGE_IGNORED = Setting.text(
    key="forge.ignored",
    label="Never propose updates for",
    description="Tools the forge leaves alone, by name, separated by commas: samtools, fastp.",
    consequence="the forge proposes nothing for these tools, ever, until you remove them here.",
    env="COMENI_FORGE_IGNORED",
)
FORGE_PINNED = Setting.text(
    key="forge.pinned",
    label="Hold where they are",
    description="Tools kept at the version the tool library has, by name, separated by commas.",
    consequence="the forge proposes nothing for them until you take them off this list.",
    env="COMENI_FORGE_PINNED",
)
FORGE = Section(
    requires="COMENI_FORGE",
    page="registry",
    key="forge",
    title="Updates from the forge",
    lede="How the forge proposes updates when upstream tools change.",
    order=10,
    settings=(FORGE_COOLDOWN, FORGE_LIMIT, FORGE_IGNORED, FORGE_PINNED),
)

AUTHOR = Setting.text(
    key="system.author",
    label="Your name",
    description=(
        "Written beside what is done here: a pipeline started, an answer given, a tool approved."
    ),
    consequence=(
        "new records carry the new name; earlier ones keep theirs. Everyone using this install is "
        "recorded under it. Empty uses the name git knows, if any."
    ),
    env="COMENI_AUTHOR",
)

SYSTEM = Section(
    page="install",
    key="system",
    title="This install",
    lede="Who is recorded as working here, what is installed, and whether each part answers.",
    order=9,
    settings=(AUTHOR, VERSIONS, DATABASE, REDIS, MODEL_SERVER),
)

WIENER_ENV = ReadOnlyHere(why="set when Comeni was installed")

CONTAINER_RUNTIME = _reported(
    "running.runtime",
    "Container runtime",
    "What runs each step's container on this computer: "
    + ", ".join(r.label for r in Runtime) + ".",
    WIENER_ENV,
)
LOST_AFTER = Setting.choice(
    key="running.lost_after",
    control=Control.SENTENCE,
    label="Mark a run as lost if it sends no updates for",
    description="How long a run can go without sending an update before Comeni marks it as lost.",
    consequence=(
        "if it is too short, a slow step (for example a STAR alignment on a large genome) can be "
        "marked lost while it is still working. If it is too long, a crashed run takes that long "
        "to show up. A lost run goes back to running if it sends an update."
    ),
    options=[("30", "30 minutes"), ("60", "1 hour"), ("120", "2 hours"), ("360", "6 hours"),
             ("720", "12 hours"), ("1440", "24 hours")],
    default="30",
    env="WIENER_LOST_AFTER_MINUTES",
)
API_TOKEN = _reported(
    "running.token",
    "Who may submit runs",
    "Whether running a pipeline needs a token. Fine without one on a laptop; needed anywhere "
    "others can reach.",
    WIENER_ENV,
)
TELEMETRY = _reported(
    "running.telemetry",
    "Run reports sent elsewhere",
    "Whether traces and timings of your runs are sent anywhere. Off unless an address was given "
    "when Comeni was installed.",
    WIENER_ENV,
)
RUNNERS = Setting.collection(
    key="running.runners",
    control=Control.RUNNERS,
    label="Places to run",
    description=(
        "Somewhere besides this computer to run a pipeline's steps: AWS Batch, Azure Batch, or a "
        "cluster you log into over SSH."
    ),
    consequence=(
        "Comeni copies only the files a run needs, keeps them there for that run only, and brings "
        "the results back here. Use a key limited to one bucket and one queue."
    ),
    fields=(
        Setting.text(key="runner.name", label="Name",
                     description="How a run sheet names it: lowercase letters, digits and dashes."),
        Setting.text(key="runner.label", label="Label",
                     description="What a run sheet shows, e.g. AWS Batch."),
        Setting.text(key="runner.kind", label="Kind",
                     description="Which service runs the steps; Wiener lists the kinds it "
                                 "can run on."),
        Setting.text(key="runner.region", label="Region",
                     description="The region, e.g. eu-west-1."),
        Setting.text(key="runner.queue", label="Job queue",
                     description="The Batch job queue's name or ARN, ENABLED and VALID; or the "
                          "scheduler's partition or queue, if any."),
        Setting.text(key="runner.bucket", label="Bucket",
                     description="The S3 bucket a run's inputs and work are copied to."),
        Setting.text(key="runner.prefix", label="Prefix",
                     description="The folder in the bucket or container Comeni may use, "
                                 "e.g. comeni."),
        Setting.text(key="runner.cli_path", label="AWS CLI path",
                     description="Where the AWS CLI is on the queue's instances, e.g. "
                          "/home/ec2-user/miniconda/bin/aws."),
        Setting.text(key="runner.access_key_id", label="Access key id",
                     description="An IAM user's access key id, limited to the bucket prefix and "
                          "the queue."),
        Setting.secret(key="runner.secret_access_key", label="Secret access key",
                       description="Stored sealed; shown only as its last four characters."),
        Setting.text(key="runner.location", label="Location",
                     description="The Batch account's region, e.g. westeurope."),
        Setting.text(key="runner.batch_account", label="Batch account",
                     description="The Batch account's name."),
        Setting.secret(key="runner.batch_account_key", label="Batch account key",
                       description="Stored sealed; shown only as its last four characters."),
        Setting.text(key="runner.storage_account", label="Storage account",
                     description="The storage account a run's inputs and work are copied to."),
        Setting.secret(key="runner.storage_account_key", label="Storage account key",
                       description="Stored sealed; shown only as its last four characters."),
        Setting.text(key="runner.container", label="Container",
                     description="The blob container in that storage account."),
        Setting.text(key="runner.host", label="Host",
                     description="The cluster's login node or the server, e.g. "
                          "login.hpc.example.org."),
        Setting.number(key="runner.port", label="Port",
                       description="The port sshd listens on; usually 22.", default=22,
                       minimum=1, maximum=65535),
        Setting.text(key="runner.user", label="User", description="Your account on the host."),
        Setting.text(key="runner.host_key", label="Host key",
                     description="The host's line from known_hosts, e.g. from ssh-keyscan; no host "
                          "is trusted on first use."),
        Setting.secret(key="runner.private_key", label="Private key",
                       description="Stored sealed; it never touches the disk, even during a run."),
        Setting.text(key="runner.remote_root", label="Folder on the host",
                     description="Where runs are kept there, e.g. /scratch/you/comeni."),
        Setting.choice(key="runner.scheduler", label="Scheduler",
                       description="What runs each step there.",
                       options=[("slurm", "Slurm"), ("pbspro", "PBS Pro"), ("lsf", "LSF"),
                                ("sge", "Grid Engine"), ("local", "No scheduler")],
                       default="slurm"),
        Setting.choice(key="runner.runtime", label="Container runtime",
                       description="What runs each step's container there. Clusters usually have "
                            "Apptainer or Singularity.",
                       options=[("", "Same as this machine"),
                                *((r.value, r.label) for r in Runtime)],
                       default=""),
        Setting.text(key="runner.shared_here", label="Shared folder here",
                     description="A folder on this machine the cluster also sees, e.g. /mnt/lab. "
                          "Files under it are read in place, never copied."),
        Setting.text(key="runner.shared_there", label="Same folder on the cluster",
                     description="That folder as the cluster sees it, e.g. /shared/lab."),
    ),
)
SOURCES = Setting.collection(
    key="running.sources",
    control=Control.SOURCES,
    label="Cloud data",
    description=(
        "Use data stored in an S3 or Azure bucket without downloading it first. Comeni only reads "
        "from it."
    ),
    consequence=(
        "Data lists the bucket's folders and a run reads the files where they are. Use a key "
        "that can read that bucket and nothing else."
    ),
    fields=(
        Setting.text(key="source.name", label="Name",
                     description="How Data names it: lowercase letters, digits and dashes."),
        Setting.text(key="source.label", label="Label",
                     description="What Data shows, e.g. Lab bucket."),
        Setting.text(key="source.kind", label="Kind",
                     description="Which storage the data is in; Wiener lists the kinds it "
                                 "can read."),
        Setting.text(key="source.region", label="Region", description="S3: the bucket's region."),
        Setting.text(key="source.bucket", label="Bucket", description="S3: the bucket's name."),
        Setting.text(key="source.access_key_id", label="Access key id",
                     description="S3: a key that can list and read the bucket, and nothing else."),
        Setting.secret(key="source.secret_access_key", label="Secret access key",
                       description="S3: stored sealed; shown only as its last four characters."),
        Setting.text(key="source.storage_account", label="Storage account",
                     description="The storage account's name."),
        Setting.secret(key="source.storage_account_key", label="Storage account key",
                       description="Stored sealed; shown only as its last four characters."),
        Setting.text(key="source.container", label="Container",
                     description="The blob container the data is in."),
        Setting.text(key="source.prefix", label="Folder",
                     description="Only this folder of the bucket or container is offered; "
                                 "empty for all."),
    ),
)
RUNNING = Section(
    page="running",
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
    description="Show tool-library detail while building: each gap and the file that would fix it.",
    consequence=(
        "on, the build also stops at every step with a gap. Off, it still says what the tool "
        "library lacks and still stops wherever it needs you."
    ),
    default=False,
    env="COMENI_DEV_MODE",
)
DEVELOPER = Section(
    requires="COMENI_FORGE",
    page="install",
    key="dev",
    title="Developer",
    lede="For the people fixing the registry: what the build would otherwise route around.",
    order=99,
    settings=(DEV_MODE,),
)

PAGES = (
    Page(key="models", title="Models",
         lede="The AI models Comeni uses, and where your text is sent.",
         icon="spark", tone="ai", order=1, tile="models.default", tile_label="AI model"),
    Page(key="running", title="Running", lede="Where your pipelines run.",
         icon="run", tone="done", order=2, tile="running.runners", tile_label="Pipelines run on"),
    Page(key="data", title="Data storage",
         lede="How long Comeni keeps each kind of file before deleting it.",
         icon="data", tone="measured", order=3, tile="retention_runs.work_succeeded_days",
         tile_label="Temporary files deleted"),
    Page(key="building", title="Building",
         lede="How the assistant works with you while you build a pipeline.",
         icon="build", tone="now", order=4),
    Page(key="appearance", title="Appearance", lede="The theme, for this browser only.",
         icon="moon", tone="ink", order=5),
    Page(key="registry", title="Registry",
         lede="The library of tools and rules Comeni builds pipelines from.",
         icon="registry", tone="regions", order=6),
    Page(key="install", title="This install",
         lede="What is installed here, and whether each part answers.",
         icon="info", tone="ink", order=7),
)
"""The Settings page's parts, in board V3's order (#696)."""

CATALOGUE = Catalogue(
    pages=PAGES,
    sections=(APPEARANCE, BUILDING, MODELS, RETENTION, RETENTION_RUNS, RUNNING, REGISTRY,
              FORGE, SYSTEM, DEVELOPER)
)
