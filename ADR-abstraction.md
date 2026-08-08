# Data Platform Studio (DPS) Architectural Abstraction

## Project Identity and Goal
Data Platform Studio (DPS) functions as a **platform composer**. Its purpose is to take a high-level data architecture design and generate production-ready artifacts (Docker Compose, Helm values, Terraform, dbt profiles, Airflow DAGs).

**The Core Principle:** All generated artifacts originate from a single source of truth: the **Canonical Project Model (`dps-core`)**. Nothing bypasses this model.

## Current State: Milestone M1 (0.2.0) Complete
The project has completed its foundational phase, successfully establishing the project model and the quality gates necessary for all future work.

*   **Canonical Project Model (`dps-core`):** The model is strictly typed, technology-agnostic, and immutable. It supports derivation (`with_*` methods) which ensures every change triggers a full invariant check (e.g., unique component IDs, connection integrity).
*   **Validation:** The system includes derived components like `ProjectGraph` (adjacency, startup ordering) and enforces invariants on construction.
*   **Quality Gates:** Development requires a robust toolchain (`ruff`, `mypy` strict, `pytest`) with a 90% branch coverage floor. The build command (`make check`) verifies all these aspects, including schema drift against the committed JSON Schema.

## Guiding Principles (Architectural Facts)
These principles, recorded in ADRs, are non-negotiable without a new architectural decision:

1.  **Clean Architecture:** Dependencies flow inward toward the project model; `core/` must never depend on outer layers (`backend/`, `frontend/`, `plugins/`).
2.  **Plugin-First:** The system is designed to be extended by isolated plugins. `Component.technology` acts as a plugin reference, and the `SettingsSchemaResolver` port defines how the core interacts with technology-specific settings.
3.  **Immutability & Derivation:** The core model must remain pristine. Any apparent change requires a new, derived instance using `with_*` methods to preserve the ability to roll back or analyze history.
4.  **Secrets Handling:** Sensitive data is managed using `SecretRef` (carrying a key/description) and must never contain the actual value within the project model.
5.  **Round-Tripping:** The system guarantees that a round trip through the model (e.g., YAML $\to$ Model $\to$ YAML) is lossless, enforced via property-based testing.

## Development Workflow
Development must be highly disciplined and documented:

*   **Flow:** The mandated development cycle is: Plan $\to$ Design $\to$ Document $\to$ Implement $\to$ Lint $\to$ Test $\to$ Refactor $\dots$
*   **Documentation Obligations:** Milestone progression requires concurrent updates to `README.md`, `ROADMAP.md` (setting next milestones), `CHANGELOG.md`, and `AGENT.md`.
*   **Next Milestone (M2):** The immediate goal is implementing the Plugin SDK, specifically defining how plugins declare their settings schemas.

***
*Note: This abstraction was compiled using the available documentation, including `README.md`, `ROADMAP.md`, `CHANGELOG.md`, `AGENT.md`, and the ADR guides.*