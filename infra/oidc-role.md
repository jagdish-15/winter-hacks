# GitHub OIDC deploy role (one-time manual setup)

`.github/workflows/deploy.yml` assumes an IAM role via GitHub's OIDC provider — no long-lived
AWS keys in the repo. A human has to create the provider and the role once, then add the role
ARN as a repo secret.

Replace `<ACCOUNT_ID>` with your 12-digit AWS account ID everywhere below. Region is `ap-south-1`.
Trust is limited to **`jagdish-15/winter-hacks`**, branch **`main`**.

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

Save as `trust-policy.json`:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Principal": {
        "Federated": "arn:aws:iam::<ACCOUNT_ID>:oidc-provider/token.actions.githubusercontent.com"
      },
      "Action": "sts:AssumeRoleWithWebIdentity",
      "Condition": {
        "StringEquals": {
          "token.actions.githubusercontent.com:aud": "sts.amazonaws.com",
          "token.actions.githubusercontent.com:sub": "repo:jagdish-15/winter-hacks:ref:refs/heads/main"
        }
      }
    }
  ]
}
```

`StringEquals` on `sub` (not `StringLike`) means only pushes to `main` in that exact repo can
assume this role. Pull requests from forks cannot.

```bash
aws iam create-role --role-name rykn-github-deploy --assume-role-policy-document file://trust-policy.json
```

---

## Step 3 — Attach deploy permissions

Save as `deploy-policy.json`. Covers exactly what `sam deploy` touches for this stack:
CloudFormation, the SAM artifact bucket, Lambda, API Gateway, DynamoDB, EventBridge Scheduler,
CloudWatch Logs, and the IAM roles SAM creates for the functions.

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "CloudFormation",
      "Effect": "Allow",
      "Action": ["cloudformation:*"],
      "Resource": [
        "arn:aws:cloudformation:ap-south-1:<ACCOUNT_ID>:stack/rykn/*",
        "arn:aws:cloudformation:ap-south-1:<ACCOUNT_ID>:stack/aws-sam-cli-managed-default/*",
        "arn:aws:cloudformation:ap-south-1:aws:transform/Serverless-2016-10-31"
      ]
    },
    {
      "Sid": "SamArtifactBucket",
      "Effect": "Allow",
      "Action": ["s3:CreateBucket", "s3:PutObject", "s3:GetObject", "s3:ListBucket", "s3:GetBucketLocation", "s3:PutBucketPolicy", "s3:PutBucketTagging", "s3:PutBucketVersioning", "s3:PutEncryptionConfiguration", "s3:PutBucketPublicAccessBlock", "s3:GetBucketPolicy", "s3:GetEncryptionConfiguration"],
      "Resource": ["arn:aws:s3:::aws-sam-cli-managed-default*", "arn:aws:s3:::aws-sam-cli-managed-default*/*"]
    },
    {
      "Sid": "StackResources",
      "Effect": "Allow",
      "Action": ["lambda:*", "apigateway:*", "dynamodb:*", "scheduler:*", "logs:*"],
      "Resource": "*"
    },
    {
      "Sid": "FunctionRoles",
      "Effect": "Allow",
      "Action": ["iam:CreateRole", "iam:DeleteRole", "iam:GetRole", "iam:PassRole", "iam:TagRole", "iam:AttachRolePolicy", "iam:DetachRolePolicy", "iam:PutRolePolicy", "iam:DeleteRolePolicy", "iam:GetRolePolicy", "iam:ListRolePolicies", "iam:ListAttachedRolePolicies"],
      "Resource": "arn:aws:iam::<ACCOUNT_ID>:role/rykn-*"
    }
  ]
}
```

```bash
aws iam put-role-policy --role-name rykn-github-deploy --policy-name rykn-deploy --policy-document file://deploy-policy.json
aws iam get-role --role-name rykn-github-deploy --query Role.Arn --output text
```

That last command prints the role ARN for Step 4.

> If a deploy fails with `AccessDenied` on a resource not listed above, add that one action rather
> than widening to `AdministratorAccess`.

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
