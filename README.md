# iOrta ERP

The new web-based ERP for i-Sing KTV, replacing the six VB6 programs
(Branch POS, Data Center, CDS, HRIS, Payroll, Scheduling).

The full plan is in the blueprint document (shared separately in Claude).

## What is here so far

| Folder | What it holds |
|---|---|
| `database/iorta_schema.sql` | The new database, draft 10. Creates the `iorta` database: 142 tables, 384 foreign keys, with seed data for PH contribution and tax tables and a starter chart of accounts. |
| `database/samples/` | Small test scripts used to check the design (a branch, rooms, rate rules, a reservation with deposit, a branch-to-branch transfer, a returned order, an aircon job order, a cashier punching in and logging in, payroll lookups and a balanced journal entry). |
| `docs/` | Notes for developers. |

## Try the database on your own PC

1. Install MariaDB 10.11 or newer (Windows installer from mariadb.org).
2. Open a command prompt in this folder and run:

   ```
   mariadb -u root -p < database\iorta_schema.sql
   mariadb -u root -p < database\samples\test_data_1.sql
   ```

3. Open the `iorta` database in HeidiSQL (it comes with the MariaDB installer) and browse the tables.

Run test scripts 1 to 7 in order on a freshly built database (each builds on the one before). Test script 8 (split payment and shift remittance) runs on its own after `seed_phase0.sql`.

## Planned technology

- **Database:** MariaDB 10.11+ (head office and each branch PC)
- **Server program:** Python with FastAPI (think of it as the "business rules" layer that every screen calls)
- **Screens:** Vue 3 + Quasar, running in a browser on the PC or on tablets
- **Branch room agent:** small Python program on the branch PC that drives the MCC board

Nothing in this repository contains passwords or real customer data. Keep it that way:
never commit `.env` files, database dumps with data, or the old VB6 source with its keys.
