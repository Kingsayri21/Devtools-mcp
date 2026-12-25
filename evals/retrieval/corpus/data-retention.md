# Data retention and security

## Retention periods
Application logs are kept for 30 days, customer records for the lifetime of the account plus 90 days, and financial documents for seven years in line with accounting rules.

## Deleting customer data
On a verified deletion request all personal data is erased from production within 30 days and from backups within 90 days. Support records the request number for the audit trail.

## Audit logs
Administrative actions such as role changes and key creation are written to an append-only audit log that staff cannot edit. Entries are searchable for one year.

## Encryption at rest
Databases and object storage use AES-256 with keys managed in a cloud key management service. Keys rotate automatically every 90 days.
