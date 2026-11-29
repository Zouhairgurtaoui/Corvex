"""Business modules with explicit public boundaries.

Cross-module consumers import contracts from corvex.modules.<name>.api.
Never import another module's domain, application internals, adapters, or storage.
Shared identifiers are framework-free values, not a shared business service.
Module roots and public APIs must be safe to import without starting infrastructure.
Enforcement tests for all dependency rules are scheduled in F05.
"""
