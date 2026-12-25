# Database

## Connection pooling
Services reach PostgreSQL through PgBouncer, which keeps a pool of at most 50 connections per service. Open connections only for the duration of a request and never hold them across network calls.

## Schema migrations
Migrations are written as forward-only SQL files reviewed in pull requests. Additive changes ship first. Destructive changes such as dropping a column wait one release so that old code keeps working.

## Backups and restore
A full snapshot of the primary runs every night and write-ahead logs stream continuously, allowing point-in-time recovery to any second in the last 14 days. Restores are rehearsed every quarter.

## Read replicas
Reporting and analytics queries run against read replicas, which lag the primary by under a second on average. Never send writes to a replica.
