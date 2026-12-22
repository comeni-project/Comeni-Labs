import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";

/** Settings → Running → Places to run (issue 618): only the chosen kind's fields, a hidden
 *  multi-line key, a check before saving, and every runner with its last check. */

const calls = vi.hoisted(() => ({ posted: [] as [string, unknown][] }));
vi.mock("../wiener/api/client", () => ({
  get: vi.fn(async () => ({
    runners: [
      { name: "local", label: "This machine", kind: "local", remote: false, destination: "", summary: "20 cores", problems: [] },
      { name: "lab-aws", label: "Lab AWS", kind: "awsbatch", remote: true, destination: "s3://b/comeni/",
        summary: "eu-west-1 · queue q", checked_at: new Date(Date.now() - 120000).toISOString(), problems: [] },
      { name: "lab-hpc", label: "Lab HPC", kind: "ssh", remote: true, destination: "h:/scratch", summary: "ana@h · Slurm",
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
import { COMMON, KINDS, Runners } from "./Runners";

const text = (key: string, label: string, help = `${label} help text here.`) => ({ key: `runner.${key}`, label, help, kind: "text" });
const FIELDS = [
  text("name", "Name"), text("label", "Label"),
  { key: "runner.kind", label: "Kind", help: "Which service runs the steps.", kind: "choice", default: "awsbatch",
    options: [{ value: "awsbatch", label: "AWS Batch" }, { value: "azurebatch", label: "Azure Batch" }, { value: "ssh", label: "SSH" }] },
  text("region", "Region", "AWS: the region, e.g. eu-west-1."), text("queue", "Job queue"), text("bucket", "Bucket"),
  text("prefix", "Prefix"), text("cli_path", "AWS CLI path"), text("access_key_id", "Access key id"),
  { key: "runner.secret_access_key", label: "Secret access key", help: "AWS: stored sealed.", kind: "secret" },
  text("location", "Location"), text("batch_account", "Batch account"),
  { key: "runner.batch_account_key", label: "Batch account key", help: "Azure: stored sealed.", kind: "secret" },
  text("storage_account", "Storage account"),
  { key: "runner.storage_account_key", label: "Storage account key", help: "Azure: stored sealed.", kind: "secret" },
  text("container", "Container"), text("host", "Host"),
  { key: "runner.port", label: "Port", help: "SSH: the port sshd listens on.", kind: "number", default: 22 },
  text("user", "User"), text("host_key", "Host key"),
  { key: "runner.private_key", label: "Private key", help: "SSH: stored sealed; never touches disk.", kind: "secret" },
  text("remote_root", "Folder on the host"),
  { key: "runner.scheduler", label: "Scheduler", help: "SSH: what runs each step there.", kind: "choice", default: "slurm",
    options: [{ value: "slurm", label: "Slurm" }, { value: "local", label: "None" }] },
  text("shared_here", "Shared folder here"), text("shared_there", "Same folder on the cluster"),
];
const STORED = [{ name: "lab-aws", label: "Lab AWS", kind: "awsbatch", region: "eu-west-1", queue: "q", bucket: "b",
                  prefix: "comeni", cli_path: "/aws", access_key_id: "AKIA", secret_access_key: { set: true, last4: "EKEY" } }];

function shown(onWrite = vi.fn()) {
  const entry = { setting: { key: "running.runners", fields: FIELDS }, shown: { value: STORED } } as never;
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <Runners entry={entry} onWrite={onWrite} />
  </QueryClientProvider>);
  return onWrite;
}

beforeEach(() => { calls.posted = []; });

it("every declared field belongs to a kind or to all of them", () => {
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

it("a new place shows only its kind's fields, with the private key in a hidden multi-line box", async () => {
  shown();
  fireEvent.click(await screen.findByRole("button", { name: "Add a place to run" }));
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

it("checks before saving with what was typed, and saves the whole list with stored secrets kept", async () => {
  const onWrite = shown();
  fireEvent.click(await screen.findByRole("button", { name: "Add a place to run" }));
  fireEvent.click(screen.getByRole("button", { name: /Cluster over SSH/ }));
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
  expect(SOURCES_SPEC.kinds.map((k) => k.id)).toEqual(["s3", "azure"]);
  expect(SOURCES_SPEC.kinds.find((k) => k.id === "s3")!.fields).toContain("secret_access_key");
  const { items } = SOURCES_SPEC.items({ sources: [{ name: "lab", label: "Lab", kind: "s3", uri: "s3://b/x/", problems: [] }], unusable: [] });
  expect(items[0]).toMatchObject({ name: "lab", summary: "s3://b/x/" });
});
