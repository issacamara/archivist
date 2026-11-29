# GCP deployment

Both development and production use gcp. Deployment configuration is pending project architecture approval.

Implement Terraform for the approved infrastructure. Define environment separation, state storage/access/locking, credentials, plan review and apply, infrastructure verification and recovery.

Define actual GitHub Actions deployments on pushes to development and main, candidate/artifact identity, deployment checks, failure handling and rollback. Verify all procedures before deployment and record required human decisions in GitHub.
