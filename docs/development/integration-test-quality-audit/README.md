# Integration quality audit data

This is a source-based audit, not a runtime SQL/component trace. See ../integration-test-quality-audit.md for the rubric and interpretations. No tests are modified or executed by these data files.

`integration-inventory.csv` has exactly 704 runnable cases, mapping to 419 distinct method definitions. Concrete runnable IDs retain inherited backend executions; source_file/source_class/source_line identify the method defining the scenario. Fields distinguish configured backend, actual setup SQL and tested-operation SQL. A PostgreSQL guard test can initialize a real server schema yet execute no SQL in its tested operation.

The real_component_path is a source-reviewed description of the tested boundary, not a promise of a complete SIEM pipeline. application_symbols_static/call_evidence/helper_source_references/fixture_source_references are static reachability evidence; a helper can contain unused alternatives. fixture_injected_dependencies and injected_dependencies include mock objects, patched methods, callbacks/clocks and forbidden-call guards. These are not all fake database results. Dynamic patch targets remain explicit where no runtime tracing was done.

Real integration means genuine components for the claimed subsystem. Partial integration includes valuable real SQL rollback/commit-ambiguity tests with Python-injected failures and real persistence with source/provider substitutes. Misclassified guards and mock-heavy error mapping should be retained as useful narrow contracts; the audit does not authorize deletion.

The prior 973-case runs at commit 77c9f91 passed three normal runs and one line-traced run with zero skips and guarded fixture cleanup. This audit reused and checked those reports; it did not start databases, mutation runs, load tests, bots or live collectors.

Checksums cover the report and these companion data files. Raw logs, credentials and production state are not included.
