# Interim CSV mismatch (retained evidence)

The 1-instance run lasted 120 seconds and console reported 5261 requests / 45 failures, but stats.csv stopped at 1586 / 14 (~40 seconds). The final CSV does not match the console; this pair is excluded from the final comparison. Both complete logs are retained, including the 3-instance gateway failures. The replacement run writes CSV to a Docker Linux volume and copies it only after exit; it asserts final CSV/console counts, duration, and actual instance count.
