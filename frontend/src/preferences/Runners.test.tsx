import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";

/** Settings → Running → Places to run (issue 618): only the chosen kind's fields, a hidden
 *  multi-line key, a check before saving, and every runner with its last check. */

const calls = vi.hoisted(() => ({ posted: [] as [string, unknown][] }));
vi.mock("../wiener/api/client", () => ({
  get: vi.fn(async () => ({
    default: "local", runners: [
      { name: "local", label: "This computer", kind: "local", kind_label: "This computer", detail: "", how_it_runs: "Every step runs here.", remote: false, destination: "", summary: "20 cores", problems: [] },
      { name: "lab-aws", label: "Lab AWS", kind: "awsbatch", kind_label: "AWS Batch", detail: "AWS Batch", how_it_runs: "Nextflow runs here; each step runs on AWS Batch (eu-west-1 · queue q).", remote: true, destination: "s3://b/comeni/",
        summary: "eu-west-1 · queue q", checked_at: new Date(Date.now() - 120000).toISOString(), problems: [] },
      { name: "lab-hpc", label: "Lab HPC", kind: "ssh", kind_label: "Cluster over SSH", detail: "Slurm", how_it_runs: "Nextflow runs on ana@login and submits each step (Slurm).", remote: true, destination: "h:/scratch", summary: "ana@h · Slurm",
        checked_at: new Date().toISOString(), problems: ["nextflow is not on the path"] },
    ],
    unusable: [{ name: "lab-azure", why: ["batch_account_key: Field required"] }],
  })),
  post: vi.fn(async (url: string, body: unknown) => {
    calls.posted.push([url, body]);
    return { name: "x", ok: false, problems: ["nextflow is not on the path"] };
  }),
}));

import { ago } from "../format";
import recorded from "../testing/wiener-kinds.json";
import { COMMON, Runners } from "./Runners";

const KINDS = recorded.runners;

const text = (key: string, label: string, description = `${label} description here.`) => ({ key: `runner.${key}`, label, description, kind: "text" });
const FIELDS = [
  text("name", "Name"), text("label", "Label"),
  { key: "runner.kind", label: "Kind", description: "Which service runs the steps.", kind: "choice", default: "awsbatch",
    options: [{ value: "awsbatch", label: "AWS Batch" }, { value: "azurebatch", label: "Azure Batch" }, { value: "ssh", label: "SSH" }] },
  text("region", "Region", "AWS: the region, e.g. eu-west-1."), text("queue", "Job queue"), text("bucket", "Bucket"),
  text("prefix", "Prefix"), text("cli_path", "AWS CLI path"), text("access_key_id", "Access key id"),
  { key: "runner.secret_access_key", label: "Secret access key", description: "AWS: stored sealed.", kind: "secret" },
  text("location", "Location"), text("batch_account", "Batch account"),
  { key: "runner.batch_account_key", label: "Batch account key", description: "Azure: stored sealed.", kind: "secret" },
  text("storage_account", "Storage account"),
  { key: "runner.storage_account_key", label: "Storage account key", description: "Azure: stored sealed.", kind: "secret" },
  text("container", "Container"), text("host", "Host"),
  { key: "runner.port", label: "Port", description: "SSH: the port sshd listens on.", kind: "number", default: 22 },
  text("user", "User"), text("host_key", "Host key"),
  { key: "runner.private_key", label: "Private key", description: "SSH: stored sealed; never touches disk.", kind: "secret" },
  text("remote_root", "Folder on the host"),
  { key: "runner.scheduler", label: "Scheduler", description: "SSH: what runs each step there.", kind: "choice", default: "slurm",
    options: [{ value: "slurm", label: "Slurm" }, { value: "local", label: "None" }] },
  text("shared_here", "Shared folder here"), text("shared_there", "Same folder on the cluster"),
];
const STORED = [{ name: "lab-aws", label: "Lab AWS", kind: "awsbatch", region: "eu-west-1", queue: "q", bucket: "b",
                  prefix: "comeni", cli_path: "/aws", access_key_id: "AKIA", secret_access_key: { set: true, last4: "EKEY" } }];

function shown(onWrite = vi.fn(), stored: unknown[] = STORED) {
  const entry = { setting: { key: "running.runners", fields: FIELDS }, shown: { value: stored } } as never;
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <Runners entry={entry} onWrite={onWrite} />
  </QueryClientProvider>);
  return onWrite;
}

beforeEach(() => { calls.posted = []; });

it("every declared field belongs to a kind or to all of them", () => {
  expect(KINDS.length).toBeGreaterThan(0);
  const placed = new Set([...COMMON, "kind", ...KINDS.flatMap((k) => k.fields)]);
  expect(FIELDS.map((f) => f.key.split(".").pop()).filter((n) => !placed.has(n!))).toEqual([]);
});

it("lists each place with its last check, what it found, and one that cannot be used with why", async () => {
  shown();
  expect(await screen.findByTestId("status-lab-aws")).toHaveTextContent("Checked 2 minutes ago");
  expect(screen.getByTestId("status-lab-hpc")).toHaveTextContent("1 problem");
  expect(screen.getByRole("list", { name: "What the check found on Lab HPC" })).toHaveTextContent("nextflow is not on the path");
  expect(screen.getByRole("listitem", { name: "lab-azure, cannot be used" })).toHaveTextContent("batch_account_key: Field required");
});

it("keeps the kinds of place out of the way until you add one, then offers each (issue 699)", async () => {
  shown();
  const add = await screen.findByRole("button", { name: "Add a place to run" });
  expect(screen.queryByRole("button", { name: "Set up AWS Batch" })).toBeNull();
  fireEvent.click(add);
  for (const label of ["AWS Batch", "Azure Batch", "Cluster over SSH"]) {
    expect(screen.getByRole("button", { name: `Set up ${label}` })).toBeTruthy();
  }
  fireEvent.click(screen.getByRole("button", { name: "Set up AWS Batch" }));
  expect(screen.getByLabelText("Region")).toBeTruthy();
});

it("lets a place that cannot be used be edited or removed", async () => {
  const onWrite = shown(vi.fn(), [...STORED, { name: "lab-azure", label: "Lab Azure", kind: "azurebatch" }]);
  const item = await screen.findByRole("listitem", { name: "lab-azure, cannot be used" });
  expect(within(item).getByRole("button", { name: "Edit lab-azure" })).toBeTruthy();
  expect(within(item).getByRole("button", { name: "Remove lab-azure" })).toBeTruthy();
  expect(within(item).queryByText("Fix it")).toBeNull();
  fireEvent.click(within(item).getByRole("button", { name: "Remove lab-azure" }));
  const [saved] = onWrite.mock.calls[0] as [Record<string, unknown>[]];
  expect(saved.map((r) => r.name)).toEqual(["lab-aws"]);
});

it("a new place shows only its kind's fields, with the private key in a hidden multi-line box", async () => {
  shown();
  fireEvent.click(await screen.findByRole("button", { name: "Add a place to run" }));
  fireEvent.click(screen.getByRole("button", { name: "Set up AWS Batch" }));
  expect(screen.getByLabelText("Region")).toBeTruthy();
  expect(screen.queryByLabelText("Host")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: /Cluster over SSH/ }));
  expect(screen.queryByLabelText("Region")).toBeNull();
  const key = screen.getByLabelText("Private key");
  expect(key.tagName).toBe("TEXTAREA");
  fireEvent.change(key, { target: { value: "-----BEGIN OPENSSH PRIVATE KEY-----\nabc\n-----END OPENSSH PRIVATE KEY-----" } });
  expect((key as HTMLTextAreaElement).value).toContain("\nabc\n");
  expect(key.className).toContain("text-security");
});

it("shows each kind's own fields, as Wiener serves them", async () => {
  shown();
  fireEvent.click(await screen.findByRole("button", { name: "Add a place to run" }));
  fireEvent.click(screen.getByRole("button", { name: "Set up AWS Batch" }));
  const kinds = KINDS.filter((k) => k.fields.length);
  expect(kinds.length).toBeGreaterThan(0);
  for (const kind of kinds) {
    fireEvent.click(screen.getByRole("button", { name: new RegExp(kind.label) }));
    for (const name of kind.fields) {
      const field = FIELDS.find((f) => f.key === `runner.${name}`);
      if (field) expect(screen.getByLabelText(field.label)).toBeInTheDocument();
    }
  }
});

it("checks before saving with what was typed, and saves the whole list with stored secrets kept", async () => {
  const onWrite = shown();
  fireEvent.click(await screen.findByRole("button", { name: "Add a place to run" }));
  fireEvent.click(screen.getByRole("button", { name: "Set up Cluster over SSH" }));
  fireEvent.change(screen.getByLabelText("Name"), { target: { value: "lab-hpc2" } });
  fireEvent.change(screen.getByLabelText("Host"), { target: { value: "login.example.org" } });
  fireEvent.change(screen.getByLabelText("Private key"), { target: { value: "KEY" } });
  fireEvent.click(screen.getByRole("button", { name: "Check before saving" }));
  expect(await screen.findByRole("list", { name: "What the check found" })).toHaveTextContent("nextflow is not on the path");
  const [url, body] = calls.posted[0] as [string, { record: Record<string, unknown> }];
  expect(url).toBe("/api/wiener/runners/check");
  expect(body.record).toMatchObject({ name: "lab-hpc2", kind: "ssh", host: "login.example.org", private_key: "KEY", port: 22, region: null });
  fireEvent.click(screen.getByRole("button", { name: "Save this place to run" }));
  const [saved] = onWrite.mock.calls[0] as [Record<string, unknown>[]];
  expect(saved.map((r) => r.name)).toEqual(["lab-aws", "lab-hpc2"]);
  expect(saved[0].secret_access_key).toBeNull();
});

it("editing keeps a stored secret unless it is replaced", async () => {
  shown();
  const card = await screen.findByRole("listitem", { name: "Lab AWS" });
  fireEvent.click(within(card).getByRole("button", { name: "Edit" }));
  expect(screen.getByText("Set, ending EKEY")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Replace" }));
  expect(screen.getByLabelText("Secret access key")).toBeTruthy();
});

it("a saved place's name is fixed and its label is what you rename (keys and one source)", async () => {
  shown();
  const card = await screen.findByRole("listitem", { name: "Lab AWS" });
  fireEvent.click(within(card).getByRole("button", { name: "Edit" }));
  expect((screen.getByLabelText("Name") as HTMLInputElement).readOnly).toBe(true);
  expect((screen.getByLabelText("Label") as HTMLInputElement).readOnly).toBe(false);
});

it("removing asks first", async () => {
  const onWrite = shown();
  const card = await screen.findByRole("listitem", { name: "Lab AWS" });
  fireEvent.click(within(card).getByRole("button", { name: "Remove Lab AWS" }));
  expect(onWrite).not.toHaveBeenCalled();
  fireEvent.click(within(card).getByRole("button", { name: "Remove Lab AWS" }));
  expect(onWrite).toHaveBeenCalledWith([]);
});

it("says how long ago a check was", () => {
  const now = Date.parse("2026-12-07T12:00:00Z");
  expect(ago("2026-12-07T11:59:40Z", now)).toBe("just now");
  expect(ago("2026-12-07T11:57:00Z", now)).toBe("3 minutes ago");
  expect(ago("2026-12-07T09:00:00Z", now)).toBe("3 hours ago");
});

it("the same editor serves cloud data, with its own kinds and words", async () => {
  const { SOURCES_SPEC } = await import("./Runners");
  // Its kinds are Wiener's, as served.
  expect(recorded.sources.map((k) => k.kind)).toEqual(["s3", "azure"]);
  expect(recorded.sources.find((k) => k.kind === "s3")!.fields).toContain("secret_access_key");
  const { items } = SOURCES_SPEC.items({ sources: [{ name: "lab", label: "Lab", kind: "s3", kind_label: "Amazon S3", uri: "s3://b/x/", problems: [] }], unusable: [] });
  expect(items[0]).toMatchObject({ name: "lab", summary: "s3://b/x/", kindLabel: "Amazon S3" });
});
