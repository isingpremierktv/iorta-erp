# Database conventions

- Table names start with their module: `org_`, `sec_`, `hr_`, `cat_`, `room_`, `rate_`, `pos_`,
  `inv_`, `pur_`, `fc_`, `ast_`, `jo_`, `pm_`, `crm_`, `sync_`, `rpt_`, `audit_`.
- Head office master records (branches, items, rooms, suppliers) use `INT UNSIGNED AUTO_INCREMENT`.
- Records created at a branch (orders, payments, stock moves, job orders) use `UUID`, generated
  by the server program as time-ordered UUIDv7, so offline branches never collide.
- Money is `DECIMAL(12,2)`; quantities `DECIMAL(14,4)`; unit costs `DECIMAL(14,6)`. Never FLOAT.
- Ledgers (`inv_stock_move`, `pos_deposit_move`, journal entries later) are never updated or
  deleted. Mistakes are fixed with a reversing row.
- Every foreign key is declared. CHECK constraints guard rules that must never be broken.
- Times are stored in Philippine time from the server clock, never from a tablet or PC clock.
- Report summary tables (`rpt_`) are rebuilt from the detail tables; never edit them by hand.
- Login sessions: one open session per user (enforced by a unique index); the server program allows a login only after a valid punch-in at that branch today.
- Biometric templates are encrypted; raw fingerprint images are never stored.
