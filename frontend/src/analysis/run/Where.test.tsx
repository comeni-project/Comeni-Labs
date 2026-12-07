import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { beforeEach, expect, it, vi } from "vitest";

/** Where it runs (issue 618): a remote runner says what is copied before anything is sent. */

const posted = vi.hoisted(() => vi.fn());
vi.mock("../../wiener/api/client", () => ({
  get: vi.fn(),
  post: vi.fn(async (url: string, body: unknown) => {
    posted(url, body);
    return { destination: "s3://lab-bucket/comeni/", files: 24, bytes: 3 * 2 ** 30 };
  }),
}));

import { Where } from "./Where";

const LOCAL = { name: "local", label: "This machine", kind: "local", remote: false, destination: "" };
const AWS = { name: "lab-aws", label: "Lab AWS", kind: "awsbatch", remote: true, destination: "s3://lab-bucket/comeni/" };

function where(chosen: string, runners = [LOCAL, AWS]) {
  const onChoose = vi.fn();
  render(
    <MemoryRouter>
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <Where runners={runners} chosen={chosen} onChoose={onChoose} params={{ reads: "/d/a.fq.gz" }} />
      </QueryClientProvider>
    </MemoryRouter>,
  );
  return onChoose;
}

beforeEach(() => posted.mockClear());

it("lists this machine and each runner, and choosing one says so", () => {
  const onChoose = where("local");
  expect(screen.getByRole("radio", { name: /This machine/ })).toBeChecked();
  fireEvent.click(screen.getByRole("radio", { name: /Lab AWS/ }));
  expect(onChoose).toHaveBeenCalledWith("lab-aws");
  expect(screen.queryByRole("note", { name: "What is copied" })).toBeNull();
  expect(posted).not.toHaveBeenCalled();
});

it("a remote runner says which files are copied where, before the run is sent", async () => {
  where("lab-aws");
  const note = await screen.findByText(/will be copied to/);
  expect(note).toHaveTextContent("These 24 files (3.0 GB) will be copied to s3://lab-bucket/comeni/ for this run, and deleted with it.");
  expect(posted).toHaveBeenCalledWith("/api/wiener/runners/lab-aws/copies", { params: { reads: "/d/a.fq.gz" } });
});

it("with only this machine, it says where another place to run is set up", () => {
  where("local", [LOCAL]);
  expect(screen.getByRole("link", { name: "Settings → Running" })).toHaveAttribute("href", "/settings#running");
});
