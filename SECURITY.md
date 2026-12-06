# Trust, privacy and operating limits

## Attestation

The operator provisions distinct random bearer, collector and fingerprint secrets. A bearer scopes submissions and all data reads to one tenant. The collector must authenticate upstream event sources, validate speaker attribution and attest the order and completeness of the entire trace. Only a valid HMAC may introduce a system event or declare complete coverage. Text from a speaker has no signing authority. Authentication cannot detect a dishonest collector, misattributed turn or an omitted event in a falsely attested complete trace.

Canonicalization validates the Pydantic model, normalizes timestamps to UTC, includes defaults, serializes sorted JSON keys with UTF-8 and compact separators, then signs the bytes using HMAC-SHA256. Signatures use the domain prefix `collector-v1` followed by a zero byte. Stored fingerprints use a distinct secret and the prefix `request-v1` followed by a zero byte. Compare signatures in constant time. The signature covers tenant, session, agent, scoped key, policy, complete flag, times, order and all turns. Supply canonical input through the reference signer. Exact replay is intentional and idempotent. Revocation, key identifiers, online rotation and replay expiry require additional production design. Rotating the fingerprint key without a migration changes the result of collision checks.

## Storage and logs

Raw text and raw signatures stay in request memory. Persisted evidence contains rule IDs, statuses, severity, fixed reasons and sequence positions. Completed records also contain opaque identifiers, timestamps, versions, digest, score and timings. Identifiers must be pseudonyms assigned by the caller. They remain visible to authorized readers. Pydantic errors are sanitized. The standard commands disable HTTP access logging and do not log request bodies or exception content from the evaluator.

The application and database triggers enforce append-only operations through the supplied connections. A host administrator can change files, drop triggers or restore a previous database. A durable tamper-evident production record would need independently anchored signed checkpoints, backup reconciliation and restricted writer identities. Disk encryption, independent backups and disaster recovery are operator responsibilities.

The local demo database persists until its owner archives or removes it. There is no automatic expiration. Choose and enforce a retention period for the deployment, including backups, WAL and derived exports. Keep a complete SQLite backup using its backup API or an offline checkpointed copy. Raw audio is never collected by this project.

## Access and availability

The supplied long-running services bind to loopback. The console uses a server-side tenant credential and has no separate end-user login. Anyone with console access can read that tenant's data. Keep the local console private. A production gateway needs TLS, operator identity, rate limits and role-separated permissions. The bearer used for the monitoring API also permits submission of unsigned partial traces. The local seed tool intentionally has access to the demo collector secret. Keep an actual collector and console in different security domains.

Settings and local files hold demo secrets. The local generator publishes a fully written mode-0600 configuration using an atomic hard link. Credentials have no public defaults. The container demo uses new temporary credentials, a read-only root filesystem, an unprivileged numeric UID and an isolated network. The optional build CA stays in a BuildKit secret mount. Dependency locks include hashes. No secrets, database files or virtual environments belong in a review artifact.

Policy code never executes turn contents or invokes external actions. The default evaluator is bounded by trace, turn and body limits. Custom evaluators run as trusted application code. Isolate a future external or untrusted adapter in a worker with a deadline, memory limits, validated responses and explicit data-sharing consent. Real financial and linguistic coverage needs domain review and representative validation data.


List and export cursors use a global monotonically increasing row number. Each query filters by tenant. Gaps between the tenant's own visible cursors may reveal aggregate activity elsewhere in the service. Traffic-isolated deployments need opaque tenant-local cursors.
