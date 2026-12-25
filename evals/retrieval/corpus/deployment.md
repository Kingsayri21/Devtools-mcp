# Deployment

## Environments
Code moves through three environments: development, staging, and production. Staging mirrors the production configuration and receives every merge to the main branch automatically.

## Rolling releases
Production deploys replace instances in batches of ten percent, waiting for health checks to pass before continuing. A full rollout normally completes in about fifteen minutes.

## Rollback procedure
If error rates climb after a release, redeploy the previous build from the release dashboard using the Revert button. The older version is back in service within five minutes. Database migrations are not reversed automatically.

## Feature flags
New behaviour ships dark behind a toggle. Product managers enable it for chosen customer cohorts or a share of traffic from the flag console, with no new deploy required.
