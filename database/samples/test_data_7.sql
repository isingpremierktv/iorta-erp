USE iorta;
-- SSS for a monthly salary of 18,200
SELECT 'SSS on 18,200' what, base_amount msc, base_amount*ee_rate_pct/100 ee, base_amount*er_rate_pct/100 er, ec_amount ec, mpf_base
 FROM pay_contrib_bracket WHERE table_id=1 AND 18200 >= salary_from AND (salary_to IS NULL OR 18200 <= salary_to);
-- Withholding tax, semi-monthly taxable pay of 20,000
SELECT 'WTax semi-monthly 20,000' what, fixed_tax + (20000-over_amount)*rate_pct/100 tax
 FROM pay_tax_bracket WHERE table_id=2 AND over_amount <= 20000 ORDER BY over_amount DESC LIMIT 1;
-- A balanced journal: one room sale with VAT, paid in cash
INSERT INTO acc_period(company_id,period_start,period_end) VALUES (1,'2026-12-01','2026-12-31');
SET @j=UUID();
INSERT INTO acc_journal(id,company_id,period_id,journal_no,book,entry_date,source_type,memo) VALUES (@j,1,1,'J-000001','sales','2026-12-22','pos_invoice','Sample room sale');
INSERT INTO acc_journal_line(id,journal_id,line_no,account_id,branch_id,debit,credit) VALUES
 (UUID(),@j,1,(SELECT id FROM acc_account WHERE code='1010'),1,1120,0),
 (UUID(),@j,2,(SELECT id FROM acc_account WHERE code='4010'),1,0,1000),
 (UUID(),@j,3,(SELECT id FROM acc_account WHERE code='2030'),1,0,120);
UPDATE acc_journal SET total_debit=1120,total_credit=1120,status='posted',posted_at=NOW() WHERE id=@j;
SELECT journal_no,status,total_debit,total_credit FROM acc_journal;
