# Deploying to Google Cloud Run

```bash
gcloud auth configure-docker us-central1-docker.pkg.dev
docker build -t us-central1-docker.pkg.dev/$PROJECT/devtools/devtools-mcp:0.1.0 .
docker push   us-central1-docker.pkg.dev/$PROJECT/devtools/devtools-mcp:0.1.0

cd deploy/cloudrun
terraform init && terraform apply -var project_id=$PROJECT -var image=<pushed image>

# add secret versions (never via Terraform state)
printf '%s' "$(openssl rand -hex 32)" | gcloud secrets versions add devtools-jwt-secret --data-file=-
printf '%s' "<github token>"          | gcloud secrets versions add devtools-github-token --data-file=-
```

Mint a token with the same secret/issuer/audience (`devtools-mcp-token`) and point an MCP
client at `<service-url>/mcp` with `Authorization: Bearer <token>`.

Notes: the file-backed tools (code search, docs, SQL) need a workspace; on Cloud Run mount a
volume or bake read-only content into the image. The sandboxed test runner needs a Docker
daemon and is therefore meant for self-hosted deployments, not Cloud Run.
