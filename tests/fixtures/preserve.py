import runpy

save = runpy.run_path("drafts.py")["save"]
rows = []
save(rows, "schedule", 1)
save(rows, "schedule", 2)
save(rows, "letter", 1)
print(rows)
raise SystemExit(0 if rows == [("schedule", 1), ("schedule", 2), ("letter", 1)] else 10)
