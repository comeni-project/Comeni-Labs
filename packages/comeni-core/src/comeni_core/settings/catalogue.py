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
    description="Choose light, dark or the same as your computer.",
    consequence="Only this browser changes.",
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
    description="How often the assistant stops to ask you something.",
    consequence=(
        
            "You are asked more or less often. What gets built stays the same, and every choice is "
            "still recorded."
        
    ),
    options=[
        ("together", "Step by step"),
        ("stop_where_needed", "Only when needed"),
        ("ask", "Ask each time"),
    ],
    described={
        "together": "It checks with you at every step.",
        "stop_where_needed": "It only asks what it can't work out.",
        "ask": "You choose when each build starts.",
    },
    default="ask",
    env="COMENI_BUILD_PACING",
)

EXPLAIN = Setting.choice(
    key="building.explain",
    label="Explain each question",
    description=(
        "Show a short explanation under each question about your data."
    ),
    consequence="Only this browser changes. You can still open or fold each explanation.",
    options=[("open", "Open"), ("collapsed", "Collapsed")],
    default="open",
    where=Where.BROWSER,
)

TIER4_ANSWERS = Setting.choice(
    key="building.tier4",
    label="Choices no rule decides",
    description=(
        "Comeni always asks you for now. Letting the AI suggest an answer is planned."
    ),
    consequence="Nothing yet. This can't be changed until the AI may suggest answers.",
    options=[("stop", "Always ask me"), ("model", "Let the AI suggest, marked")],
    default="stop",
    env="COMENI_BUILD_TIER4",
    unavailable=Designed(where="letting the AI suggest answers comes later"),
)

BUILDING = Section(
    page="building",
    key="building",
    title="Building",
    lede="How the assistant works with you.",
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
        "How Comeni reaches an AI model, on this computer or online."
    ),
    consequence="Anything using a removed connection stops until you pick another model.",
    fields=(
        Setting.choice(
            key="connection.provider", label="Provider",
            description="Who provides the model.",
            options=[(p.id, p.label) for p in PROVIDERS],
            default="custom",
        ),
        Setting.text(
            key="connection.name",
            label="Name",
            description="What this connection is called here.",
        ),
        Setting.choice(
            key="connection.server",
            label="Server",
            description="The kind of server at this address.",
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
                "The server's address. Leave it empty for an online provider."
            ),
        ),
        Setting.secret(
            key="connection.key",
            label="Key",
            description=(
                "The provider's key. It is stored sealed."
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
    description="The model Comeni uses unless you pick another one for a task.",
    consequence=(
        "Your text goes to wherever this model runs. A model on this computer keeps it here."
    ),
    of="models.connections",
    env="COMENI_AI_MODEL",
)
SENT = "what this task sends goes to wherever the model you pick runs."
MODEL_WANT = _purpose(
    "want",
    "Understanding your request",
    "Works out what you are asking for. This task deserves your strongest model.",
    "Its text goes to wherever the model you pick runs.",
)
MODEL_TALK = _purpose(
    "talk",
    "Asking you questions",
    "Writes the questions you are asked and reads your answers. A small model is enough.",
    "Its text goes to wherever the model you pick runs.",
)
MODEL_TIER4 = _purpose(
    "tier4",
    "Suggesting answers",
    "Suggests an answer when no rule decides. You always check it.",
    "Its text goes to wherever the model you pick runs.",
)
MODEL_READBACK = _purpose(
    "readback",
    "Summarising the pipeline",
    "Says in one sentence what the pipeline will do, so you can check it.",
    "Its text goes to wherever the model you pick runs.",
)
MODEL_FORGE = _purpose(
    "forge",
    "Adding new tools",
    "Drafts the description of a new tool for someone to review.",
    "Its text goes to wherever the model you pick runs.",
)
MODEL_FORGE_REVIEW = _purpose(
    "forge_review", "Reviewing new tools",
    "Comments on each drafted tool. It stays off until you pick a model.",
    "Picking a model turns it on. Its text goes to wherever that model runs.",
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
    "The folder the tools are read from.",
)
REGISTRY_LAYERS = _reported(
    "registry.layers",
    "Layers",
    "Extra tool folders stacked on the registry, in order.",
)
REGISTRY_RELEASE = Setting.text(
    key="registry.release",
    control=Control.RELEASE,
    label="Registry version",
    description=(
        "The version of the tool library new pipelines are built from."
    ),
    consequence=(
        "New pipelines follow it. Pipelines you already built keep their version."
    ),
    env="MENDEL_REGISTRY_RELEASE",
    default="latest",
)
VERSIONS = _reported(
    "system.versions", "Versions", "The version of each part of this install."
)
DATABASE = _reported("system.database", "Database", "Whether the database answers.")
REDIS = _reported("system.redis", "Task queue", "Whether the queue that runs AI tasks answers.")
MODEL_SERVER = _reported(
    "system.model",
    "Default model's server",
    "Whether the default model's server answers.",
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
    "The text an AI model sends back. It can quote your sample files.",
    (
        "Old responses are deleted. Your decisions are kept, so you can still see how each "
        "pipeline was built."
    ),
    "30", "COMENI_RETENTION_MODEL_REPLIES_DAYS",
)
DRAFTS = _limit(
    "retention.drafts_days", "Unfinished pipelines",
    "Pipelines you started and never finished, with their chat.",
    "A pipeline nobody opens for this long is deleted. Its runs are kept.",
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
    "The files Nextflow writes while a run works. They can be very large.",
    "Deleting them frees disk space. You keep your results but can't resume the run.",
    "0", "WIENER_RETENTION_WORK_SUCCEEDED_DAYS", when_it_ends=True,
)
WORK_FAILED = _limit(
    "retention_runs.work_failed_days", "Temporary files, failed or stopped runs",
    "The same files from a run that failed or that you stopped.",
    "Keeping them lets you see what went wrong. Once deleted, a resumed run starts over.",
    "7", "WIENER_RETENTION_WORK_FAILED_DAYS", when_it_ends=True,
)
RUNS = _limit(
    "retention_runs.runs_days", "Finished runs and results",
    "Everything about a finished run, results included.",
    "The whole run is deleted. Only set a limit if you need the disk space.",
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
        "Let Comeni download common reference genomes such as human GRCh38."
    ),
    consequence=(
        "Each genome is downloaded once and checked before use. Nothing about your data is sent."
    ),
    default=False,
    env="COMENI_REFERENCE_DOWNLOADS",
)
REGISTRY = Section(
    page="registry",
    key="registry",
    title="Version and downloads",
    lede="The tools new pipelines are built from.",
    order=8,
    settings=(REGISTRY_RELEASE, REGISTRY_ROOT, REGISTRY_LAYERS, REFERENCE_DOWNLOADS),
)
FORGE_COOLDOWN = Setting.number(
    key="forge.cooldown_days",
    label="Wait before proposing an update",
    description="How many days an upstream change must settle before the forge proposes it.",
    consequence=(
        "A longer wait means fewer proposals that arrive later."
    ),
    default=3, minimum=0, maximum=60, env="COMENI_FORGE_COOLDOWN_DAYS",
)
FORGE_LIMIT = Setting.number(
    key="forge.limit",
    label="Proposals at once",
    description="How many update proposals may be open at once.",
    consequence=(
        "Each proposal uses AI calls and runs tests on this computer."
    ),
    default=3, minimum=1, maximum=20, env="COMENI_FORGE_LIMIT",
)
FORGE_IGNORED = Setting.text(
    key="forge.ignored",
    label="Never propose updates for",
    description="Tools the forge never proposes updates for.",
    consequence="The forge leaves these tools alone until you remove them.",
    env="COMENI_FORGE_IGNORED",
)
FORGE_PINNED = Setting.text(
    key="forge.pinned",
    label="Hold where they are",
    description="Tools kept at the version they have now.",
    consequence="The forge proposes nothing for them until you remove them.",
    env="COMENI_FORGE_PINNED",
)
FORGE = Section(
    requires="COMENI_FORGE",
    page="registry",
    key="forge",
    title="Updates from the forge",
    lede="How the forge proposes tool updates.",
    order=10,
    settings=(FORGE_COOLDOWN, FORGE_LIMIT, FORGE_IGNORED, FORGE_PINNED),
)

PUBLISHING_TOKEN = Setting.secret(
    key="publishing.github_token",
    label="GitHub token for the forge",
    description="Needs write access to the registry repository's contents.",
    consequence=(
        "The forge opens pull requests and publishes releases with it. It is kept encrypted."
    ),
    env="COMENI_FORGE_GITHUB_TOKEN",
)
PUBLISHING_REPOSITORY = Setting.text(
    key="publishing.repository",
    label="Registry repository",
    description="A fork, or the registry itself if you can write to it.",
    consequence="New tools are proposed to it and releases are published from it.",
    default="comeni-project/comeni-registry",
    env="MENDEL_REGISTRY_REPO",
)
PUBLISHING = Section(
    requires="COMENI_FORGE",
    page="registry",
    key="publishing",
    title="Publishing",
    lede="Used by the forge to propose tools and publish releases.",
    order=11,
    settings=(PUBLISHING_TOKEN, PUBLISHING_REPOSITORY),
)

AUTHOR = Setting.text(
    key="system.author",
    label="Your name",
    description=(
        "The name written beside what you do here."
    ),
    consequence=(
        "New records carry the new name. Older records keep theirs."
    ),
    env="COMENI_AUTHOR",
)

SETUP_CARD = Setting.toggle(
    key="system.setup_card",
    label="Setup card on Home",
    description="Show the setup card on Home until everything in it is done.",
    consequence="Only the card changes. Nothing you set up is undone.",
    default=True,
)
TOURS_FINISHED = Setting.text(
    key="system.tours_finished",
    label="Tours finished",
    description="The tours finished on this install.",
    consequence="The setup card counts a tour as done while it is listed here.",
    default="",
    group=DETAILS,
)
EXAMPLE_ANALYSIS = Setting.text(
    key="system.example_analysis",
    label="Example analysis",
    description="The analysis the tour opened from the example pipeline.",
    consequence="The tour opens this analysis. Cleared, it opens a new copy of the example.",
    default="",
    group=DETAILS,
)
DATA_FOLDERS = _reported(
    "system.data_folders",
    "Data folders",
    "The folders Comeni reads your data from. They are set when Comeni is installed.",
    group=None,
)

SYSTEM = Section(
    page="install",
    key="system",
    title="This install",
    lede="Who works here and what is installed.",
    order=9,
    settings=(AUTHOR, DATA_FOLDERS, SETUP_CARD, VERSIONS, DATABASE, REDIS, MODEL_SERVER,
              TOURS_FINISHED, EXAMPLE_ANALYSIS),
)

WIENER_ENV = ReadOnlyHere(why="set when Comeni was installed")

CONTAINER_RUNTIME = _reported(
    "running.runtime",
    "Container runtime",
    "The program that runs each step's container here.",
    WIENER_ENV,
)
LOST_AFTER = Setting.choice(
    key="running.lost_after",
    control=Control.SENTENCE,
    label="Mark a run as lost if it sends no updates for",
    description="How long a run can stay silent before Comeni calls it lost.",
    consequence=(
        
            "Too short and a slow step looks lost while it still works. Too long and a crash takes "
            "longer to show up."
        
    ),
    options=[("30", "30 minutes"), ("60", "1 hour"), ("120", "2 hours"), ("360", "6 hours"),
             ("720", "12 hours"), ("1440", "24 hours")],
    default="30",
    env="WIENER_LOST_AFTER_MINUTES",
)
AT_ONCE_HERE = Setting.choice(
    key="running.at_once_here",
    label="Runs at once on this computer",
    description="How many runs this computer starts at the same time. The rest wait their turn.",
    consequence=(
        "More at once finishes a batch sooner, but each run gets less of the computer."
    ),
    options=[("1", "1"), ("2", "2"), ("4", "4"), ("8", "8"), ("any", "No limit")],
    default="any",
    env="WIENER_AT_ONCE_HERE",
)
API_TOKEN = _reported(
    "running.token",
    "Who may submit runs",
    "Whether running a pipeline needs a token.",
    WIENER_ENV,
)
TELEMETRY = _reported(
    "running.telemetry",
    "Run reports sent elsewhere",
    "Whether run traces are sent anywhere. Off unless set up at install.",
    WIENER_ENV,
)
RUNNERS = Setting.collection(
    key="running.runners",
    control=Control.RUNNERS,
    label="Places to run",
    description=(
        "Run steps somewhere other than this computer."
    ),
    consequence=(
        "Comeni copies only the files a run needs and brings the results back here."
    ),
    fields=(
        Setting.text(key="runner.name", label="Name",
                     description="A short name with lowercase letters, digits and dashes."),
        Setting.text(key="runner.label", label="Label",
                     description="The name shown when you start a run."),
        Setting.text(key="runner.kind", label="Kind",
                     description="The service that runs the steps."),
        Setting.text(key="runner.region", label="Region",
                     description="The region the service runs in."),
        Setting.text(key="runner.queue", label="Job queue",
                     description="The job queue, or the cluster's queue if it has one."),
        Setting.text(key="runner.bucket", label="Bucket",
                     description="The S3 bucket a run's files are copied to."),
        Setting.text(key="runner.prefix", label="Prefix",
                     description="The folder in the bucket that Comeni may use."),
        Setting.text(key="runner.cli_path", label="AWS CLI path",
                     description="Where the AWS command line tool is on the machines."),
        Setting.text(key="runner.access_key_id", label="Access key id",
                     description="A key limited to that bucket and queue."),
        Setting.secret(key="runner.secret_access_key", label="Secret access key",
                       description="It is stored sealed."),
        Setting.text(key="runner.location", label="Location",
                     description="The region of the Batch account."),
        Setting.text(key="runner.batch_account", label="Batch account",
                     description="The name of the Batch account."),
        Setting.secret(key="runner.batch_account_key", label="Batch account key",
                       description="It is stored sealed."),
        Setting.text(key="runner.storage_account", label="Storage account",
                     description="The storage account a run's files are copied to."),
        Setting.secret(key="runner.storage_account_key", label="Storage account key",
                       description="It is stored sealed."),
        Setting.text(key="runner.container", label="Container",
                     description="The container in that storage account."),
        Setting.text(key="runner.host", label="Host",
                     description="The cluster's login address."),
        Setting.number(key="runner.port", label="Port",
                       description="The port to connect to, usually 22.", default=22,
                       minimum=1, maximum=65535),
        Setting.text(key="runner.user", label="User", description="Your account on the cluster."),
        Setting.text(key="runner.host_key", label="Host key",
                     description=(
                         "The cluster's line from known_hosts. No host is trusted blindly."
                     )),
        Setting.secret(key="runner.private_key", label="Private key",
                       description="It is stored sealed and never written to disk."),
        Setting.text(key="runner.remote_root", label="Folder on the host",
                     description="The folder on the cluster where runs are kept."),
        Setting.choice(key="runner.scheduler", label="Scheduler",
                       description="What schedules each step on the cluster.",
                       options=[("slurm", "Slurm"), ("pbspro", "PBS Pro"), ("lsf", "LSF"),
                                ("sge", "Grid Engine"), ("local", "No scheduler")],
                       default="slurm"),
        Setting.choice(key="runner.runtime", label="Container runtime",
                       description="What runs containers on the cluster.",
                       options=[("", "Same as this machine"),
                                *((r.value, r.label) for r in Runtime)],
                       default=""),
        Setting.choice(key="runner.at_once", label="Runs at once",
                       description="How many runs this place starts at the same time.",
                       options=[("", "No limit"), ("1", "1"), ("2", "2"), ("4", "4"), ("8", "8"),
                                ("16", "16"), ("32", "32")],
                       default=""),
        Setting.text(key="runner.shared_here", label="Shared folder here",
                     description="A folder here that the cluster can also see."),
        Setting.text(key="runner.shared_there", label="Same folder on the cluster",
                     description="The same folder as the cluster sees it."),
    ),
)
SOURCES = Setting.collection(
    key="running.sources",
    control=Control.SOURCES,
    label="Cloud data",
    description=(
        "Use data from an S3 or Azure bucket without downloading it."
    ),
    consequence=(
        "Comeni only reads the bucket. Give it a key that can do nothing else."
    ),
    fields=(
        Setting.text(key="source.name", label="Name",
                     description="A short name with lowercase letters, digits and dashes."),
        Setting.text(key="source.label", label="Label",
                     description="The name shown in Data."),
        Setting.text(key="source.kind", label="Kind",
                     description="Where the data is stored."),
        Setting.text(key="source.region", label="Region", description=(
            "The region the bucket is in."
        )),
        Setting.text(key="source.bucket", label="Bucket", description="The name of the bucket."),
        Setting.text(key="source.access_key_id", label="Access key id",
                     description="A key that can only read this bucket."),
        Setting.secret(key="source.secret_access_key", label="Secret access key",
                       description="It is stored sealed."),
        Setting.text(key="source.storage_account", label="Storage account",
                     description="The storage account's name."),
        Setting.secret(key="source.storage_account_key", label="Storage account key",
                       description="It is stored sealed."),
        Setting.text(key="source.container", label="Container",
                     description="The container the data is in."),
        Setting.text(key="source.prefix", label="Folder",
                     description="Only this folder is offered. Leave it empty for all."),
    ),
)
RUNNING = Section(
    page="running",
    key="running",
    title="Running",
    lede="Where pipelines run.",
    order=7,
    served_by="wiener",
    settings=(RUNNERS, SOURCES, LOST_AFTER, AT_ONCE_HERE, CONTAINER_RUNTIME, API_TOKEN,
              TELEMETRY),
)

DEV_MODE = Setting.toggle(
    key="dev.mode",
    label="Dev mode",
    description="Show what the tool library is missing while you build.",
    consequence=(
        "The build also stops at every step with a gap."
    ),
    default=False,
    env="COMENI_DEV_MODE",
)
DEVELOPER = Section(
    requires="COMENI_FORGE",
    page="install",
    key="dev",
    title="Developer",
    lede="For people fixing the tool library.",
    order=99,
    settings=(DEV_MODE,),
)

PAGES = (
    Page(key="models", title="Models",
         lede="The AI models Comeni uses and where your text goes.",
         icon="spark", tone="ai", order=1, tile="models.default", tile_label="AI model"),
    Page(key="running", title="Running", lede="Where your pipelines run.",
         icon="run", tone="done", order=2, tile="running.runners", tile_label="Pipelines run on"),
    Page(key="data", title="Data storage",
         lede="How long Comeni keeps each kind of file.",
         icon="data", tone="measured", order=3, tile="retention_runs.work_succeeded_days",
         tile_label="Temporary files deleted"),
    Page(key="building", title="Building",
         lede="How the assistant works with you.",
         icon="build", tone="now", order=4),
    Page(key="appearance", title="Appearance", lede="How Comeni looks in this browser.",
         icon="moon", tone="ink", order=5),
    Page(key="registry", title="Registry",
         lede="The tools Comeni builds pipelines from.",
         icon="registry", tone="regions", order=6),
    Page(key="install", title="This install",
         lede="What is installed here and whether it works.",
         icon="info", tone="ink", order=7),
)
"""The Settings page's parts, in board V3's order (#696)."""

CATALOGUE = Catalogue(
    pages=PAGES,
    sections=(APPEARANCE, BUILDING, MODELS, RETENTION, RETENTION_RUNS, RUNNING, REGISTRY,
              FORGE, PUBLISHING, SYSTEM, DEVELOPER)
)
