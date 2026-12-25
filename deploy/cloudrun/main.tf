# Cloud Run deployment (stateless, scales to zero). Untested sample: review before applying.
# Secrets are referenced from Secret Manager; add secret *versions* out-of-band:
#   printf '%s' "$(openssl rand -hex 32)" | gcloud secrets versions add devtools-jwt-secret --data-file=-

terraform {
  required_providers {
    google = { source = "hashicorp/google", version = "~> 6.0" }
  }
}

variable "project_id" { type = string }
variable "region" {
  type    = string
  default = "us-central1"
}
variable "image" {
  type        = string
  description = "e.g. us-central1-docker.pkg.dev/PROJECT/devtools/devtools-mcp:0.1.0"
}
variable "jwt_issuer" {
  type    = string
  default = "devtools-mcp"
}
variable "jwt_audience" {
  type    = string
  default = "devtools-mcp-clients"
}

provider "google" {
  project = var.project_id
  region  = var.region
}

resource "google_service_account" "mcp" {
  account_id   = "devtools-mcp"
  display_name = "devtools-mcp runtime"
}

resource "google_secret_manager_secret" "jwt" {
  secret_id = "devtools-jwt-secret"
  replication {
    auto {}
  }
}

resource "google_secret_manager_secret" "github" {
  secret_id = "devtools-github-token"
  replication {
    auto {}
  }
}

resource "google_secret_manager_secret_iam_member" "jwt" {
  secret_id = google_secret_manager_secret.jwt.id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.mcp.email}"
}

resource "google_secret_manager_secret_iam_member" "github" {
  secret_id = google_secret_manager_secret.github.id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.mcp.email}"
}

resource "google_cloud_run_v2_service" "mcp" {
  name     = "devtools-mcp"
  location = var.region
  ingress  = "INGRESS_TRAFFIC_ALL"

  template {
    service_account = google_service_account.mcp.email
    timeout         = "300s"
    max_instance_request_concurrency = 40

    scaling {
      min_instance_count = 0
      max_instance_count = 5
    }

    containers {
      image = var.image
      ports { container_port = 8000 }

      resources {
        limits = { cpu = "1", memory = "512Mi" }
      }

      env {
        name  = "DEVTOOLS_TRANSPORT"
        value = "streamable-http"
      }
      env {
        name  = "DEVTOOLS_JWT_ISSUER"
        value = var.jwt_issuer
      }
      env {
        name  = "DEVTOOLS_JWT_AUDIENCE"
        value = var.jwt_audience
      }
      env {
        name  = "DEVTOOLS_TRUSTED_PROXY_HOPS"
        value = "1"
      }
      env {
        name = "DEVTOOLS_JWT_SECRET"
        value_source {
          secret_key_ref {
            secret  = google_secret_manager_secret.jwt.secret_id
            version = "latest"
          }
        }
      }
      env {
        name = "DEVTOOLS_GITHUB_TOKEN"
        value_source {
          secret_key_ref {
            secret  = google_secret_manager_secret.github.secret_id
            version = "latest"
          }
        }
      }

      startup_probe {
        http_get { path = "/healthz" }
        period_seconds = 5
        failure_threshold = 6
      }
      liveness_probe {
        http_get { path = "/healthz" }
        period_seconds = 30
      }
    }
  }
}

# The app enforces JWT auth itself, so Cloud Run itself accepts public traffic.
resource "google_cloud_run_v2_service_iam_member" "public" {
  name     = google_cloud_run_v2_service.mcp.name
  location = var.region
  role     = "roles/run.invoker"
  member   = "allUsers"
}

output "url" {
  value = google_cloud_run_v2_service.mcp.uri
}
