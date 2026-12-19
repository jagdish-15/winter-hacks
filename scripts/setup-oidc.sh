#!/usr/bin/env bash
# Creates the GitHub OIDC provider and the deploy role from infra/oidc-role.md
# (Steps 1-3). Run it yourself: it uses whatever AWS credentials you have
# configured, and it creates real IAM resources.
#
#   aws configure          # once, with your own access key
#   bash scripts/setup-oidc.sh
#
# Idempotent: re-running updates the trust policy and permissions in place.
# On Windows, run from Git Bash. If an argument comes through mangled into a
# path, re-run as: MSYS_NO_PATHCONV=1 bash scripts/setup-oidc.sh

set -euo pipefail

REPO="${REPO:-jagdish-15/winter-hacks}"
BRANCH="${BRANCH:-main}"
# GitHub puts immutable numeric IDs in the OIDC subject claim, so the token says
# repo:<owner>@<owner_id>/<repo>@<repo_id>:ref:... and not the plain repo path.
# The trust policy accepts both forms. Re-read these after moving the repo with:
#   gh api repos/<owner>/<repo> --jq '"\(.owner.login)@\(.owner.id)/\(.name)@\(.id)"'
REPO_IDS="${REPO_IDS:-jagdish-15@186592959/winter-hacks@1500337432}"
ROLE_NAME="${ROLE_NAME:-rykn-github-deploy}"
POLICY_NAME="rykn-deploy"
PROVIDER_HOST="token.actions.githubusercontent.com"
INFRA_DIR="$(cd "$(dirname "$0")/../infra" && pwd)"

if ! command -v aws >/dev/null 2>&1; then
  echo "aws CLI not found. Install it, then run 'aws configure'." >&2
  exit 1
fi

ACCOUNT_ID="$(aws sts get-caller-identity --query Account --output text)"
echo "AWS account:  $ACCOUNT_ID"
echo "Repo/branch:  $REPO @ $BRANCH"
echo "Role:         $ROLE_NAME"
echo

PROVIDER_ARN="arn:aws:iam::${ACCOUNT_ID}:oidc-provider/${PROVIDER_HOST}"

# Step 1 - the OIDC provider is one per AWS account, so it may already exist.
# An existing one may have been made for another tool with a different audience;
# without sts.amazonaws.com in its client ID list every assume-role fails with
# "Not authorized to perform sts:AssumeRoleWithWebIdentity".
if aws iam get-open-id-connect-provider \
    --open-id-connect-provider-arn "$PROVIDER_ARN" >/dev/null 2>&1; then
  AUDIENCES="$(aws iam get-open-id-connect-provider \
    --open-id-connect-provider-arn "$PROVIDER_ARN" \
    --query 'ClientIDList' --output text | tr '\t' ' ')"
  case " $AUDIENCES " in
    *" sts.amazonaws.com "*)
      echo "[1/3] OIDC provider present, audience already correct."
      ;;
    *)
      aws iam add-client-id-to-open-id-connect-provider \
        --open-id-connect-provider-arn "$PROVIDER_ARN" \
        --client-id sts.amazonaws.com
      echo "[1/3] OIDC provider present but was missing the sts.amazonaws.com"
      echo "      audience (had: ${AUDIENCES:-none}). Added it."
      ;;
  esac
else
  aws iam create-open-id-connect-provider \
    --url "https://${PROVIDER_HOST}" \
    --client-id-list sts.amazonaws.com >/dev/null
  echo "[1/3] Created OIDC provider."
fi

TRUST_JSON="$(sed \
  -e "s|<ACCOUNT_ID>|${ACCOUNT_ID}|g" \
  -e "s|<REPO_IDS>|${REPO_IDS}|g" \
  -e "s|<REPO>|${REPO}|g" \
  -e "s|<BRANCH>|${BRANCH}|g" \
  "$INFRA_DIR/github-oidc-trust-policy.json")"

DEPLOY_JSON="$(sed -e "s|<ACCOUNT_ID>|${ACCOUNT_ID}|g" \
  "$INFRA_DIR/github-oidc-deploy-policy.json")"

# Step 2 - the role itself, trusted only by this repo on this branch.
if aws iam get-role --role-name "$ROLE_NAME" >/dev/null 2>&1; then
  aws iam update-assume-role-policy \
    --role-name "$ROLE_NAME" \
    --policy-document "$TRUST_JSON"
  echo "[2/3] Role already existed, trust policy updated."
else
  aws iam create-role \
    --role-name "$ROLE_NAME" \
    --description "GitHub Actions deploy role for ${REPO} (${BRANCH})" \
    --assume-role-policy-document "$TRUST_JSON" >/dev/null
  echo "[2/3] Created role."
fi

# Step 3 - deploy permissions.
aws iam put-role-policy \
  --role-name "$ROLE_NAME" \
  --policy-name "$POLICY_NAME" \
  --policy-document "$DEPLOY_JSON"
echo "[3/3] Attached inline policy ${POLICY_NAME}."

ROLE_ARN="$(aws iam get-role --role-name "$ROLE_NAME" --query Role.Arn --output text)"

echo
echo "Role ARN: $ROLE_ARN"
echo
echo "Only needed the first time, or if the ARN above ever changes -"
echo "store it as a repo secret (run this yourself):"
echo "  gh secret set AWS_DEPLOY_ROLE_ARN --body \"$ROLE_ARN\""
echo
echo "If the secret is already set, nothing else to do here: re-run the"
echo "failed job on GitHub, or push to main for a fresh deploy."
