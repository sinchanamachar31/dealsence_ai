# Contribution boundaries and proposed PR

## Source history

- AI parent `9258348` supplies the local MiniLM and TF-IDF workflow, the
  objective-based match service, evidence explanations, offline evaluation,
  and enterprise, creator and admin console work.
- Live intelligence parent `06ed1f6` supplies the PostgreSQL foundation,
  Community and Instagram flows, external candidate support, active roster
  filtering, account security and authorized monitoring.
- Integration work combines the routers and frontend paths, retains the two
  scoring paths, introduces the profile-only Studio API and UI, and adds the
  integration tests, fixture runner and documentation. The enterprise router
  equals the incoming version. The two tracked simulation database snapshots
  are inherited from the incoming parent and are unchanged.

## Suggested PR title

Integrate Community and role console with read-only AI Match Studio

## Summary for reviewers

The Studio workflow ranks active simulated profiles without comment ingestion
or legacy listing writes. It preserves the existing read-only database role,
enforces an additional Studio read token for protected runtimes and reports
the inference mode per recommendation. The UI displays evidence gaps, price
estimates and historical benchmark results separately from weighted fit.

See [verification](AI_TEST_REPORT.md) for test scope and
[PostgreSQL integration](AI_POSTGRES_INTEGRATION.md) for the remaining live
validation. Before release, review the incoming ranking defaults, confirm
the repository's intended treatment of the incoming database snapshots,
and validate role permissions and creator identities on an approved,
already provisioned disposable target. No PR was published by this work.
