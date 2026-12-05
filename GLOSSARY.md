# Cognee Extensions

A context for extending Cognee with external knowledge sources and model providers.

## Language

**Source Document**:
A document in an external knowledge source with an identity that persists across revisions.

**Document Version**:
A revision of a source document identified by the source's version information.

**Temporal Knowledge Base**:
A knowledge base that represents the evolution of business data and supports retrieval of knowledge in its historical context.

**Current Version**:
The latest published version of a source document, used for current-state retrieval.

**Version Time**:
The source-authoritative time of a document version.

**Import Time**:
The time when a document version is imported into the knowledge base.

**Event Time**:
The time of a fact or event described in document content. A document may contain zero or multiple event times.

**DuckDB Connection**:
A saved link between one backend-accessible local DuckDB file and one native
Cognee Dataset, owned by the personal deployment's default user.

**Selected Relation**:
A schema-qualified table or view explicitly included in a DuckDB Connection's
query and future graph-build scope.

**Temporal Fact**:
A materialized operational metric with a source relation, metric identity,
Event Time, and value. A refresh reconciles the value for the same identity
and event period.
