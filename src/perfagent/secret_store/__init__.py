"""F8 secret store: encrypted per-project secrets and project environments.

- ``keyfile``: the hardened private key file helper (also used for the GitHub credential key).
- ``keys``: where the store's keys come from (``PERFAGENT_SECRET_KEYS`` or the local key file).
- ``crypto``: AES-GCM sealing bound to the secret's organization, project, environment, purpose and name.
- ``store``: row helpers for the routes and for run-time resolution.

Values are write-only: no route ever returns one.
"""
