# Moving data from the old system

The old databases are a **source only**. Nothing of their structure is
kept. Each import script reads the old tables, cleans the data, and
writes into the new tables, and it can be re-run safely (it skips rows
already imported, matching on the old key kept in a mapping table).

## Order of import

| Step | From (old) | To (new) | Notes |
|---|---|---|---|
| 1 | t_master branch tables, settings | org_company, org_branch, org_setting | Per-branch constants hidden in each VB6 build are entered as settings by hand |
| 2 | HRIS employee tables | hr_employee, hr_employee_profile, hr_position | Clean government numbers; flag duplicates |
| 3 | Users / cashiers | sec_user | **Passwords are not migrated** (the old ones are reversibly encrypted). Everyone sets a new password at first login |
| 4 | Item and composite tables (shrink_pct) | cat_item, cat_uom, cat_recipe, cat_recipe_line | Composite items become recipes; shrink % becomes yield % |
| 5 | Room and rate tables | room_type, room, rate_plan, rate_rule | Rate zones are rebuilt as rules and checked with the rate simulator against old bills |
| 6 | Vendors (global_db.s_vendors) | pur_supplier | Merge duplicates by TIN or name |
| 7 | Opening stock per branch | inv_stock_move (type opening) | From a fresh physical count on cutover day, not from old balances |
| 8 | Job orders (joborder) | ast_asset, jo_job_order | Open jobs only; closed history kept as a read-only export |
| 9 | Payroll masters, loans, YTD | pay_rate, pay_loan, opening YTD figures | Year-to-date totals are needed for the annual tax computation |
| 10 | Sales history | rpt_* summary tables | Two years of history loaded into the summary tables only, so reports and forecasts have a baseline from day one |

Raw transactions from the old system are not copied into the new
ledgers. They stay available read-only in the old database for audits.

## Each script will

1. Run inside one transaction per batch.
2. Write a row to an `import_map` table (old key -> new id).
3. Produce a reconciliation report: counts and totals old vs new.

## Cutover per branch (summary)

Run the new POS beside the old one for a short parallel period at the
pilot branch, compare daily totals, then switch. The detailed cutover
steps are in the blueprint.
