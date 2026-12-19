# GitHub OIDC deploy role (one-time manual setup)

`.github/workflows/deploy.yml` assumes an IAM role via GitHub's OIDC provider — no long-lived
AWS keys in the repo. A human has to create the provider and the role once, then add the role
ARN as a repo secret.

Replace `<ACCOUNT_ID>` with your 12-digit AWS account ID everywhere below. Region is `ap-south-1`.
Trust is limited to **`jagdish-15/winter-hacks`**, branch **`main`**.

## Shortcut: Steps 1–3 in one command

Once the AWS CLI is configured with your own credentials, this does the provider, the role and the
policy, fills in your account ID for you, and prints the role ARN for Step 4:

```bash
aws configure
bash scripts/setup-oidc.sh
```

It is idempotent — re-running updates the trust policy and permissions in place. The policy
documents it applies live in [`github-oidc-trust-policy.json`](github-oidc-trust-policy.json) and
[`github-oidc-deploy-policy.json`](github-oidc-deploy-policy.json); review or edit those rather
than the script. The manual walkthrough below is the same thing step by step.

---

## Step 1 — Create the GitHub OIDC identity provider

One per AWS account. Skip if `token.actions.githubusercontent.com` is already listed under
**IAM → Identity providers**.

**Console:** IAM → Identity providers → Add provider → OpenID Connect
- Provider URL: `https://token.actions.githubusercontent.com` → Get thumbprint
- Audience: `sts.amazonaws.com`
- Add provider

**CLI:**

```bash
aws iam create-open-id-connect-provider --url https://token.actions.githubusercontent.com --client-id-list sts.amazonaws.com
```

---

## Step 2 — Create the deploy role

The trust policy is [`github-oidc-trust-policy.json`](github-oidc-trust-policy.json). Copy it,
replacing `<ACCOUNT_ID>` with your account ID, `<REPO>` with `jagdish-15/winter-hacks`,
`<BRANCH>` with `main`, and `<REPO_IDS>` as described next.

**The subject claim is not what most tutorials show.** GitHub sends immutable numeric IDs in it:

```
repo:jagdish-15@186592959/winter-hacks@1500337432:ref:refs/heads/main
```

not the plain `repo:jagdish-15/winter-hacks:ref:refs/heads/main`. A policy matching only the plain
form fails every deploy with `Not authorized to perform sts:AssumeRoleWithWebIdentity`, which looks
identical to a missing permission. Hence `<REPO_IDS>` — read the current values with:

```bash
gh api repos/jagdish-15/winter-hacks --jq '"\(.owner.login)@\(.owner.id)/\(.name)@\(.id)"'
```

The policy lists both forms, and `StringEquals` on a list is an OR, so it works whichever GitHub
sends. `StringEquals` rather than `StringLike` means only pushes to `main` in that exact repo can
assume the role — pull requests from forks cannot.

```bash
aws iam create-role --role-name rykn-github-deploy --assume-role-policy-document file://trust-policy.json
```

---

## Step 3 — Attach deploy permissions

The permissions policy is [`github-oidc-deploy-policy.json`](github-oidc-deploy-policy.json) —
copy it with `<ACCOUNT_ID>` replaced. It covers exactly what `sam deploy` touches for this stack:
CloudFormation, the SAM artifact bucket, Lambda, API Gateway, DynamoDB, EventBridge Scheduler,
CloudWatch Logs, and the IAM roles SAM creates for the functions.

```bash
aws iam put-role-policy --role-name rykn-github-deploy --policy-name rykn-deploy --policy-document file://deploy-policy.json
aws iam get-role --role-name rykn-github-deploy --query Role.Arn --output text
```

That last command prints the role ARN for Step 4.

> If a deploy fails with `AccessDenied` on an action the policy does not cover, add that one action
> rather than widening to `AdministratorAccess`.

---

## Step 4 — Add the repo secret

GitHub → repo **Settings → Secrets and variables → Actions → New repository secret**
- Name: `AWS_DEPLOY_ROLE_ARN`
- Value: `arn:aws:iam::<ACCOUNT_ID>:role/rykn-github-deploy`

Or:

```bash
gh secret set AWS_DEPLOY_ROLE_ARN --body "arn:aws:iam::<ACCOUNT_ID>:role/rykn-github-deploy"
```

---

## Step 5 — First deploy from a laptop

The first deploy is done by hand so the stack and the SAM artifact bucket exist before CI ever
runs (and so you see the changeset once):

```bash
sam build && sam deploy --guided
```

Accept the defaults from `samconfig.toml` (stack `rykn`, region `ap-south-1`, `CAPABILITY_IAM`).
After that, every push to `main` deploys automatically.

---

## Step 6 — Turn the live ingest on (only when you want it running)

The 15-min METAR schedule ships **disabled** so nothing polls while you build:

```bash
sam deploy --parameter-overrides State=ENABLED
```

Set it back to `State=DISABLED` to stop the polling.

---

## Revoking access

Delete the role (`aws iam delete-role --role-name rykn-github-deploy`, after
`aws iam delete-role-policy --role-name rykn-github-deploy --policy-name rykn-deploy`) or
remove the `AWS_DEPLOY_ROLE_ARN` secret. Either one stops CI from reaching AWS.
