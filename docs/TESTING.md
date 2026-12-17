# Testing Plan

## Unit Tests (Implemented)

Run locally from `backend/`:

```bash
pytest
```

- [x] `test_router.py` — route registration, path parameters, 404/405 handling, `ApiError` catching
- [x] `test_responses.py` — Function URL v2 response envelope, `Decimal` JSON serialization
- [x] `test_validation.py` — strict `int_field` (rejects `bool`, `float`, `str`, non-positive), `str_field`, `uuid_field`
- [x] `test_geo.py` — `haversine_km` distance accuracy and symmetry
- [x] `test_ddb_helpers.py` — `TABLE_PREFIX` resolution and `ExpressionAttributeNames` alias builder

## Integration & Concurrency Tests (TODO)

- [ ] Transaction tests with `moto[dynamodb]` for `POST /claims` (idempotency, `STOCK_TOO_LOW`, `EXCEEDS_NEED`)
- [ ] Mid-route request change flow (`PUT /requests/...` -> `GET /runs` -> `POST /claims/{id}/adjust`)
- [ ] `scripts/concurrency_test.py` — N concurrent threads claiming the last remaining stock (at most one succeeds)
- [ ] `scripts/invariants.py` — verify stock conservation and request balance invariants after load
