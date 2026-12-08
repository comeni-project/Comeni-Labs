# Run on AWS Batch

Run a pipeline's steps on AWS Batch while Nextflow and the results stay on this machine. Use it
when a run needs more cores or memory than this machine has.

What happens to your data, in full:

- **Copied for that run only.** The files the run reads are copied to the S3 bucket and prefix
  you name, under `runs/<run>/inputs/`. Nothing else in their folders is copied. The run sheet
  lists how many files and how much data before you start.
- **Each step runs in AWS.** Its working files go to `runs/<run>/work/` in the same bucket.
- **Results come back here,** into the run's own folder, as for a run on this machine.
- **Deleted with the run.** When the run's working files are cleared (Settings → Data
  retention: runs), or the run is deleted, Comeni deletes `runs/<run>/` from the bucket.
- **Your keys stay sealed.** The secret key is stored sealed with `COMENI_SETTINGS_KEY`. Only
  Wiener's worker opens it at launch, and it reaches Nextflow through the process environment.
  It is never written to a file, a log or the pipeline.

Comeni makes no claim about how AWS stores or handles the copies. That is between your lab and
AWS.

## Before you start

You need an AWS account, and someone who can create resources in it. Then:

1. **An S3 bucket** in the region you will use, for example `lab-comeni`. Add a lifecycle rule
   that expires objects under your prefix after a few days. Comeni deletes each run's copies
   itself; the rule catches anything left behind if a deletion fails.
2. **A Batch compute environment and job queue.** The instances need the AWS CLI. An Amazon
   Linux AMI with Miniconda's `aws` at `/home/ec2-user/miniconda/bin/aws` is the usual choice;
   [Nextflow's AWS Batch guide](https://www.nextflow.io/docs/latest/aws.html) describes it. The
   queue must be **ENABLED** and **VALID**.
3. **An instance role** for the compute environment that can read and write the bucket prefix.
4. **An IAM user for Comeni**, with an access key, limited to that prefix and that queue. This
   policy is a starting point; compare it with the permissions
   [Nextflow's AWS guide](https://www.nextflow.io/docs/latest/aws.html) lists for the version
   you run. Replace `lab-comeni`, `comeni` and the queue:

   ```json
   {
     "Version": "2012-10-17",
     "Statement": [
       {"Effect": "Allow", "Action": ["s3:ListBucket", "s3:GetBucketLocation"],
        "Resource": "arn:aws:s3:::lab-comeni",
        "Condition": {"StringLike": {"s3:prefix": ["comeni/*"]}}},
       {"Effect": "Allow", "Action": ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"],
        "Resource": "arn:aws:s3:::lab-comeni/comeni/*"},
       {"Effect": "Allow", "Action": [
          "batch:SubmitJob", "batch:CancelJob", "batch:TerminateJob", "batch:TagResource",
          "batch:DescribeJobs", "batch:ListJobs", "batch:DescribeJobQueues",
          "batch:DescribeComputeEnvironments", "batch:DescribeJobDefinitions",
          "batch:RegisterJobDefinition",
          "ecs:DescribeTasks", "ecs:DescribeContainerInstances", "logs:GetLogEvents"],
        "Resource": "*"}
     ]
   }
   ```

   Batch's describe and list actions do not support resource-level limits, which is why that
   statement names `*`. Restrict `SubmitJob` to your queue's ARN if your organisation requires it.

`COMENI_SETTINGS_KEY` must be set in `.env` for Wiener as well as Mendel, or the secret cannot be
saved. `make dev` passes it to both.

## Add the runner

1. Open **Settings → Running → Places to run** and add one.
2. Give it a **Name** (lowercase letters, digits and dashes, such as `lab-aws`) and a **Label**
   (what the run sheet shows).
3. Fill in the **Region**, **Job queue**, **Bucket**, **Prefix** and **AWS CLI path**, and the
   IAM user's **Access key id** and **Secret access key**.

A runner whose settings cannot be used, for example a missing secret or a queue name with a
space, is not offered on the run sheet. Wiener's `GET /api/wiener/runners` lists it under
`unusable`, with the reason.

To check a runner before the first run, `POST /api/wiener/runners/<name>/check`. It writes, reads
and deletes one object under the prefix, and checks that the queue is ENABLED and VALID.

## Run

On an analysis's **Run** page, open the menu on the run button (**Run on … ▾**) and choose your
runner. Each place says what it would do with the data; the **What happens** panel says how many
files, and how much data, will be copied and where. **Run on <label>** starts it. The choice is
remembered for the analysis's next run.

Run → Console shows Nextflow's output as usual. It does not open a shell beside a remote run
(`MW0105`), because the steps did not run on this machine.

## Check a first run

The first real run on a new account is worth watching. Check that:

- the run's tasks appear in the Batch console, under your queue;
- `runs/<run>/inputs/` and `runs/<run>/work/` appear in the bucket while it runs;
- the results arrive in the run's folder here, and Run shows each step's progress;
- after the run's working files are cleared (or the run is deleted), `runs/<run>/` is gone from
  the bucket;
- nothing in the run's folder (`site.config`, `params.json`, `console.log`) contains the secret
  key.

## Limits

- Azure Batch works the same way: [Run on Azure Batch](run-on-azure-batch.md). A cluster you
  reach over SSH: [Run on a cluster over SSH](run-on-a-cluster.md).
- Files on this machine are copied each run. Data in a [cloud data source](cloud-data.md) on S3 is
  read from its bucket by the steps, with the runner's key, which must be able to read it; other
  cloud data reaches the steps through signed links.
- Cancelling a run stops Nextflow here, which cancels its Batch jobs.
