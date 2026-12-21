# ADR-001: Modular Monolith

## Status
Accepted for this POC.

## Decision
Use one FastAPI deployable with separate domain/application modules and infrastructure adapters.

## Rationale
The POC needs local simplicity, transactional database operations, and clear architecture boundaries.
Extracting services before measured scaling, ownership, or availability requirements would add unnecessary
network and operations complexity.
