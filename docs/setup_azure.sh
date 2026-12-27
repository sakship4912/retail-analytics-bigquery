#!/usr/bin/env bash
# One-time Azure setup for the Retail Analytics API. Run it in Azure Cloud Shell (Bash).
# Safe to run again: it reuses what already exists.
set -euo pipefail

OWNER=sakship4912
REPO=retail-analytics-bigquery
GROUP=return-buyer-rg
APP=return-buyer
ENVIRONMENT=return-buyer-env
LOCATION="${LOCATION:-centralindia}"
IDENTITY=return-buyer-github

echo "1/5 Turning on Container Apps for your subscription (can take a few minutes)"
az provider register --namespace Microsoft.App --wait

echo "2/5 Creating a resource group and environment in $LOCATION"
az group create --name "$GROUP" --location "$LOCATION" --output none
if ! az containerapp env show -n "$ENVIRONMENT" -g "$GROUP" --output none 2>/dev/null; then
  # Log storage is off, because it is billed separately. Live logs still work.
  az containerapp env create -n "$ENVIRONMENT" -g "$GROUP" --location "$LOCATION" \
    --logs-destination none --output none
fi

echo "3/5 Creating the app with a sample image (GitHub replaces it on the first deployment)"
if ! az containerapp show -n "$APP" -g "$GROUP" --output none 2>/dev/null; then
  az containerapp create -n "$APP" -g "$GROUP" --environment "$ENVIRONMENT" \
    --image mcr.microsoft.com/k8se/quickstart:latest \
    --ingress external --target-port 8080 \
    --cpu 0.25 --memory 0.5Gi --min-replicas 0 --max-replicas 1 --output none
fi

echo "4/5 Creating an identity for GitHub Actions, limited to this resource group"
CLIENT_ID=$(az ad app list --display-name "$IDENTITY" --query "[0].appId" -o tsv)
if [ -z "$CLIENT_ID" ]; then
  CLIENT_ID=$(az ad app create --display-name "$IDENTITY" --query appId -o tsv)
fi
SP_ID=$(az ad sp list --filter "appId eq '$CLIENT_ID'" --query "[0].id" -o tsv)
if [ -z "$SP_ID" ]; then
  SP_ID=$(az ad sp create --id "$CLIENT_ID" --query id -o tsv)
fi
SUBSCRIPTION_ID=$(az account show --query id -o tsv)
TENANT_ID=$(az account show --query tenantId -o tsv)
az role assignment create --assignee-object-id "$SP_ID" --assignee-principal-type ServicePrincipal \
  --role Contributor --scope "/subscriptions/$SUBSCRIPTION_ID/resourceGroups/$GROUP" --output none

echo "5/5 Letting the main branch of $OWNER/$REPO sign in without a password"
# Repositories created after 15 July 2026 include the owner and repository ids in the subject.
IDS=$(curl -fsS "https://api.github.com/repos/$OWNER/$REPO" | jq -r '"\(.owner.id) \(.id)"')
read -r OWNER_ID REPO_ID <<<"$IDS"
SUBJECT="repo:$OWNER@$OWNER_ID/$REPO@$REPO_ID:ref:refs/heads/main"
FOUND=$(az ad app federated-credential list --id "$CLIENT_ID" --query "[?subject=='$SUBJECT'] | length(@)" -o tsv)
if [ "$FOUND" = "0" ]; then
  az ad app federated-credential create --id "$CLIENT_ID" --output none --parameters "$(jq -n --arg s "$SUBJECT" \
    '{name:"github-main",issuer:"https://token.actions.githubusercontent.com",subject:$s,audiences:["api://AzureADTokenExchange"]}')"
fi

cat <<EOF

Done. Add these three under GitHub > Settings > Secrets and variables > Actions > Variables:

AZURE_CLIENT_ID        $CLIENT_ID
AZURE_TENANT_ID        $TENANT_ID
AZURE_SUBSCRIPTION_ID  $SUBSCRIPTION_ID

App address: https://$(az containerapp show -n "$APP" -g "$GROUP" --query properties.configuration.ingress.fqdn -o tsv)
EOF
