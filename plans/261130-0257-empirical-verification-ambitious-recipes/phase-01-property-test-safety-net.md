# Phase 1: Property-test safety net

Priority P1, 1 day, no dependencies. Status: completed 2026-11-30.

## Objective

Pin the current behavior of the contract normalizer, fingerprint and scope
validation with generated inputs before phases 2 to 4 change them. The suite has
162 test files and none generate inputs today.

## Constraint

Tests must use only the standard library. Use `random.Random(seed)` with a fixed
default seed, an override through an environment variable, and the seed printed
in every failure message so a failure can be replayed.

## Files

- Create `tests/property_support.py`: a small generator of valid contracts
  (criteria count, IDs, scopes drawn from a temporary repository's files, both
  evidence types, shared check IDs) and a set of single-step mutators (unknown
  key, wrong type, traversal path, `.rig`/`.git` path, duplicate ID, oversized
  text).
- Create `tests/test_acceptance_contract_properties.py`.
- Create `tests/test_scope_validation_properties.py` covering
  `change_evidence.normalize_files` and `normalize_cwd`.

## Properties

1. `normalize(normalize(c)) == normalize(c)` for every generated valid contract.
2. The fingerprint is unchanged by key order and by criteria order.
3. Every semantic mutation of a valid contract (description, scope, argv, cwd,
   evidence type, revision) changes the fingerprint.
4. Every invalid mutation raises `ContractError` or the `EvidenceError` of the
   scope helpers it calls; no other exception type escapes and nothing is
   written to disk.
5. No normalized scope path is absolute, contains `..`, resolves outside the
   repository, or starts with `.rig` or `.git` in any letter case.
6. `requirements(contract)` is deterministic and contains each shared check ID
   once.
7. A golden fingerprint for three fixed contracts, so later phases prove that
   contracts without the new fields keep their fingerprints.

## Steps

1. Write the generator and mutators.
2. Write the properties with about 200 cases each; keep the added runtime under
   ten seconds.
3. Run `python3 tests/run_tests.py --pattern 'test_*properties.py'`.
4. If a property fails on current code, record it as a bug with the seed and fix
   it in a separate commit before continuing.

## Success criteria

- All seven properties pass on the unchanged modules, or each failure is a filed
  and fixed bug.
- Replaying with the printed seed reproduces a deliberately injected failure.
- The full suite stays green.

## Outcome

- `tests/property_support.py`, `tests/test_acceptance_contract_properties.py`
  and `tests/test_scope_validation_properties.py` were added.
- Contract normalization, fingerprinting and requirements projection held on
  every generated case.
- Two defects were found and fixed in `scripts/change_evidence.py`
  `normalize_files`: an over-long file name raised an uncaught `OSError`
  (reached through contract scopes too), and a leaf `..` under a missing
  directory, such as `missing/..`, was accepted as a file scope.
